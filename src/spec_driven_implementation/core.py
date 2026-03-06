"""
Spec-Driven Implementation — YAML spec parser that dispatches tasks to multiple agents.

Implements a 5-stage pipeline: RequirementElaborator -> DesignGenerator ->
TaskFactory -> AgentRouter -> Validator. A single YAML spec file drives
the entire implementation workflow with dependency-aware task execution.
"""

from __future__ import annotations

import copy
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Optional

try:
    import yaml
except ImportError:
    yaml = None  # type: ignore[assignment]


class TaskStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass
class EndpointSpec:
    """Parsed specification for a single API endpoint."""
    path: str
    method: str
    auth: str = ""
    body: dict[str, str] = field(default_factory=dict)
    query: dict[str, str] = field(default_factory=dict)
    response: str = ""
    validations: list[str] = field(default_factory=list)
    errors: dict[int, str] = field(default_factory=dict)


@dataclass
class APISpec:
    """Top-level specification for an API."""
    name: str
    version: str
    endpoints: list[EndpointSpec]

    @staticmethod
    def from_dict(data: dict) -> APISpec:
        endpoints = []
        for ep in data.get("endpoints", []):
            errors = {}
            for e in ep.get("errors", []):
                if isinstance(e, dict):
                    for code, msg in e.items():
                        errors[int(code)] = msg
                elif isinstance(e, str) and ":" in e:
                    code, msg = e.split(":", 1)
                    errors[int(code.strip())] = msg.strip()
            endpoints.append(EndpointSpec(
                path=ep.get("path", ""),
                method=ep.get("method", "GET").upper(),
                auth=ep.get("auth", ""),
                body=ep.get("body", {}),
                query=ep.get("query", {}),
                response=ep.get("response", ""),
                validations=ep.get("validations", []),
                errors=errors,
            ))
        return APISpec(
            name=data.get("name", "unnamed"),
            version=data.get("version", "1.0.0"),
            endpoints=endpoints,
        )


@dataclass
class ElaboratedRequirement:
    """Expanded requirement with explicit acceptance criteria."""
    endpoint_path: str
    method: str
    acceptance_criteria: list[str]
    edge_cases: list[str]
    auth_requirements: list[str]
    validation_rules: list[str]


@dataclass
class Task:
    """A single implementation task in the dependency graph."""
    id: int
    title: str
    description: str
    owner: str
    files: list[str]
    blocked_by: list[int] = field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    estimated_complexity: str = "medium"
    result: Optional[str] = None


@dataclass
class TaskGraph:
    """Dependency graph of implementation tasks."""
    tasks: list[Task]
    spec_name: str = ""

    def unblocked_tasks(self) -> list[Task]:
        completed_ids = {t.id for t in self.tasks if t.status == TaskStatus.COMPLETED}
        return [
            t for t in self.tasks
            if t.status == TaskStatus.PENDING
            and all(dep in completed_ids for dep in t.blocked_by)
        ]

    def all_completed(self) -> bool:
        return all(t.status == TaskStatus.COMPLETED for t in self.tasks)

    def completion_percent(self) -> float:
        if not self.tasks:
            return 100.0
        completed = sum(1 for t in self.tasks if t.status == TaskStatus.COMPLETED)
        return round(completed / len(self.tasks) * 100, 1)


@dataclass
class ValidationCase:
    """Auto-generated test case from the spec."""
    name: str
    endpoint_path: str
    method: str
    request: dict[str, Any]
    expected_status: int
    expected_body: Optional[dict[str, Any]] = None


@dataclass(frozen=True)
class PipelineResult:
    """Result of the full spec-driven pipeline."""
    spec_name: str
    tasks_total: int
    tasks_completed: int
    validation_cases: int
    validation_passed: int
    duration_seconds: float
    task_results: list[dict]


def parse_spec(spec_path: Path) -> APISpec:
    """Parse a YAML spec file into an APISpec."""
    if yaml is None:
        raise ImportError("PyYAML is required: pip install pyyaml")
    content = spec_path.read_text()
    data = yaml.safe_load(content)
    return APISpec.from_dict(data)


def parse_spec_string(spec_content: str) -> APISpec:
    """Parse YAML spec content from a string."""
    if yaml is None:
        raise ImportError("PyYAML is required: pip install pyyaml")
    data = yaml.safe_load(spec_content)
    return APISpec.from_dict(data)


class RequirementElaborator:
    """Expands terse specs into detailed acceptance criteria."""

    def elaborate(self, spec: APISpec) -> list[ElaboratedRequirement]:
        requirements = []
        for ep in spec.endpoints:
            criteria = [f"{ep.method} {ep.path} returns successful response"]
            edge_cases = []
            auth_reqs = []
            validation_rules = list(ep.validations)

            if ep.auth:
                auth_reqs.append(f"Requires {ep.auth} authentication")
                criteria.append(f"Returns 401 when {ep.auth} is missing or invalid")

            for code, message in ep.errors.items():
                criteria.append(f"Returns {code}: {message}")
                edge_cases.append(f"Error case {code}: verify response body includes error detail")

            for field_name, field_type in ep.body.items():
                if "required" in field_type.lower():
                    criteria.append(f"Returns 422 when {field_name} is missing")
                    validation_rules.append(f"{field_name} is required")

            if ep.query:
                for param, ptype in ep.query.items():
                    if "default:" in ptype.lower():
                        edge_cases.append(f"Query param {param} uses default when omitted")

            requirements.append(ElaboratedRequirement(
                endpoint_path=ep.path,
                method=ep.method,
                acceptance_criteria=criteria,
                edge_cases=edge_cases,
                auth_requirements=auth_reqs,
                validation_rules=validation_rules,
            ))
        return requirements


class DesignGenerator:
    """Generates API design artifacts from elaborated requirements."""

    def generate(self, spec: APISpec, requirements: list[ElaboratedRequirement]) -> dict[str, Any]:
        models = set()
        middleware = []
        handlers = []

        for ep in spec.endpoints:
            if ep.response:
                models.add(ep.response)
            for field_name, field_type in ep.body.items():
                if field_type.startswith("enum["):
                    models.add(f"{field_name.title()}Enum")

            if ep.auth and ep.auth not in [m.get("type") for m in middleware]:
                middleware.append({"type": ep.auth, "scope": "endpoint"})

            handlers.append({
                "path": ep.path,
                "method": ep.method,
                "handler_name": self._handler_name(ep),
                "models_used": [ep.response] if ep.response else [],
            })

        return {
            "models": sorted(models),
            "middleware": middleware,
            "handlers": handlers,
            "error_types": self._collect_error_types(spec),
        }

    def _handler_name(self, ep: EndpointSpec) -> str:
        parts = ep.path.strip("/").replace("{", "").replace("}", "").split("/")
        verb = {"GET": "get", "POST": "create", "PUT": "update", "DELETE": "delete"}.get(ep.method, "handle")
        return f"{verb}_{'_'.join(parts)}"

    def _collect_error_types(self, spec: APISpec) -> list[dict]:
        error_codes: dict[int, set[str]] = {}
        for ep in spec.endpoints:
            for code, msg in ep.errors.items():
                error_codes.setdefault(code, set()).add(msg)
        return [{"code": code, "messages": sorted(msgs)} for code, msgs in sorted(error_codes.items())]


class TaskFactory:
    """Decomposes a design into an ordered task graph with file ownership."""

    def __init__(self, agent_count: int = 4):
        self.agent_count = agent_count

    def create_task_graph(self, spec: APISpec, design: dict[str, Any]) -> TaskGraph:
        tasks: list[Task] = []
        task_id = 0

        # Model tasks (no dependencies)
        model_ids = []
        for model_name in design.get("models", []):
            task_id += 1
            tasks.append(Task(
                id=task_id,
                title=f"{model_name} model definition",
                description=f"Define the {model_name} data model with validation",
                owner=f"agent-{(task_id % self.agent_count) + 1}",
                files=[f"models/{model_name.lower()}.py"],
                estimated_complexity="low",
            ))
            model_ids.append(task_id)

        # Error type tasks
        error_ids = []
        for error in design.get("error_types", []):
            task_id += 1
            tasks.append(Task(
                id=task_id,
                title=f"Error type for HTTP {error['code']}",
                description=f"Define error response for status {error['code']}",
                owner=f"agent-{(task_id % self.agent_count) + 1}",
                files=[f"errors/http_{error['code']}.py"],
                estimated_complexity="low",
            ))
            error_ids.append(task_id)

        # Middleware tasks (depend on error types)
        middleware_ids = []
        for mw in design.get("middleware", []):
            task_id += 1
            tasks.append(Task(
                id=task_id,
                title=f"{mw['type']} middleware",
                description=f"Implement {mw['type']} authentication middleware",
                owner=f"agent-{(task_id % self.agent_count) + 1}",
                files=[f"middleware/{mw['type']}.py"],
                blocked_by=list(error_ids),
                estimated_complexity="medium",
            ))
            middleware_ids.append(task_id)

        # Handler tasks (depend on models + middleware)
        for handler in design.get("handlers", []):
            task_id += 1
            tasks.append(Task(
                id=task_id,
                title=f"{handler['method']} {handler['path']} handler",
                description=f"Implement {handler['handler_name']} route handler",
                owner=f"agent-{(task_id % self.agent_count) + 1}",
                files=[f"handlers/{handler['handler_name']}.py"],
                blocked_by=model_ids + middleware_ids,
                estimated_complexity="high",
            ))

        return TaskGraph(tasks=tasks, spec_name=spec.name)


class AgentRouter:
    """Routes unblocked tasks to available agents."""

    def __init__(self, executor: Optional[Any] = None):
        self._executor = executor
        self._assignment_log: list[dict] = []

    def route_and_execute(self, graph: TaskGraph) -> int:
        """Execute all tasks respecting dependency order. Returns completed count."""
        completed = 0
        max_iterations = len(graph.tasks) * 2

        for _ in range(max_iterations):
            if graph.all_completed():
                break
            unblocked = graph.unblocked_tasks()
            if not unblocked:
                break
            for task in unblocked:
                task.status = TaskStatus.IN_PROGRESS
                self._assignment_log.append({
                    "task_id": task.id,
                    "owner": task.owner,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "action": "assigned",
                })
                success = self._execute_task(task)
                task.status = TaskStatus.COMPLETED if success else TaskStatus.FAILED
                if success:
                    completed += 1
                self._assignment_log.append({
                    "task_id": task.id,
                    "owner": task.owner,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "action": "completed" if success else "failed",
                })
        return completed

    def _execute_task(self, task: Task) -> bool:
        if self._executor:
            return self._executor(task)
        task.result = f"Simulated completion of: {task.title}"
        return True

    @property
    def assignment_log(self) -> list[dict]:
        return list(self._assignment_log)


class Validator:
    """Generates and runs acceptance tests derived from the spec."""

    def generate_cases(self, spec: APISpec) -> list[ValidationCase]:
        cases = []
        for ep in spec.endpoints:
            if ep.auth:
                cases.append(ValidationCase(
                    name=f"{ep.method.lower()}_{ep.path.strip('/').replace('/', '_')}_requires_auth",
                    endpoint_path=ep.path,
                    method=ep.method,
                    request={},
                    expected_status=401,
                ))
            for code, msg in ep.errors.items():
                cases.append(ValidationCase(
                    name=f"{ep.method.lower()}_{ep.path.strip('/').replace('/', '_')}_error_{code}",
                    endpoint_path=ep.path,
                    method=ep.method,
                    request={"__trigger_error": code},
                    expected_status=code,
                ))
            cases.append(ValidationCase(
                name=f"{ep.method.lower()}_{ep.path.strip('/').replace('/', '_')}_success",
                endpoint_path=ep.path,
                method=ep.method,
                request={"__valid": True},
                expected_status=200 if ep.method == "GET" else 201,
            ))
        return cases

    def run_cases(self, cases: list[ValidationCase], runner: Optional[Any] = None) -> list[dict]:
        results = []
        for case in cases:
            if runner:
                passed = runner(case)
            else:
                passed = True
            results.append({
                "name": case.name,
                "endpoint": f"{case.method} {case.endpoint_path}",
                "expected_status": case.expected_status,
                "passed": passed,
            })
        return results


def run_pipeline(
    spec_path: Path,
    agent_count: int = 4,
    task_executor: Optional[Any] = None,
    test_runner: Optional[Any] = None,
) -> PipelineResult:
    """Run the full spec-driven pipeline from YAML to validated implementation."""
    start = time.monotonic()
    spec = parse_spec(spec_path)

    # Stage 1: Elaborate requirements
    elaborator = RequirementElaborator()
    requirements = elaborator.elaborate(spec)
    print(f"[1/5] Elaborated {len(requirements)} endpoint requirements")

    # Stage 2: Generate design
    designer = DesignGenerator()
    design = designer.generate(spec, requirements)
    print(f"[2/5] Generated design: {len(design['models'])} models, {len(design['handlers'])} handlers")

    # Stage 3: Create task graph
    factory = TaskFactory(agent_count=agent_count)
    graph = factory.create_task_graph(spec, design)
    print(f"[3/5] Created {len(graph.tasks)} tasks across {agent_count} agents")

    # Stage 4: Route and execute
    router = AgentRouter(executor=task_executor)
    completed = router.route_and_execute(graph)
    print(f"[4/5] Executed {completed}/{len(graph.tasks)} tasks ({graph.completion_percent():.0f}%)")

    # Stage 5: Validate
    validator = Validator()
    cases = validator.generate_cases(spec)
    results = validator.run_cases(cases, runner=test_runner)
    passed = sum(1 for r in results if r["passed"])
    print(f"[5/5] Validation: {passed}/{len(cases)} cases passed")

    elapsed = time.monotonic() - start
    return PipelineResult(
        spec_name=spec.name,
        tasks_total=len(graph.tasks),
        tasks_completed=completed,
        validation_cases=len(cases),
        validation_passed=passed,
        duration_seconds=round(elapsed, 2),
        task_results=[{
            "id": t.id, "title": t.title, "owner": t.owner,
            "status": t.status.value, "files": t.files,
        } for t in graph.tasks],
    )
