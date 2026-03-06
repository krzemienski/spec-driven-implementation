#!/usr/bin/env python3
"""Basic usage of spec-driven-implementation.

Demonstrates the YAML spec → multi-agent build pipeline:
1. Parse a YAML specification
2. Elaborate requirements
3. Generate a design
4. Build a dependency-aware task graph
5. Route tasks to agents and validate
"""

from pathlib import Path
from spec_driven_implementation.core import (
    AgentRouter,
    DesignGenerator,
    RequirementElaborator,
    TaskFactory,
    Validator,
    parse_spec,
    run_pipeline,
)


EXAMPLE_SPEC = """
project:
  name: "user-auth-service"
  version: "1.0.0"
  description: "Authentication microservice with JWT tokens"

endpoints:
  - path: /auth/login
    method: POST
    request:
      body:
        email: string
        password: string
    response:
      status: 200
      body:
        token: string
        expires_at: string
    errors:
      - status: 401
        description: "Invalid credentials"

  - path: /auth/refresh
    method: POST
    request:
      body:
        refresh_token: string
    response:
      status: 200
      body:
        token: string
        expires_at: string

  - path: /users/me
    method: GET
    auth: required
    response:
      status: 200
      body:
        id: string
        email: string
        created_at: string

models:
  User:
    fields:
      id: string
      email: string
      password_hash: string
      created_at: datetime
  Token:
    fields:
      access_token: string
      refresh_token: string
      expires_at: datetime

constraints:
  - "JWT tokens must expire within 1 hour"
  - "Passwords must be bcrypt hashed"
  - "Rate limit: 10 login attempts per minute per IP"
"""


def main() -> None:
    # --- 1. Parse the YAML spec ---
    print("=== Parsing Spec ===\n")
    spec = parse_spec(EXAMPLE_SPEC)
    print(f"Project: {spec.project_name} v{spec.version}")
    print(f"Endpoints: {len(spec.endpoints)}")
    print(f"Models: {len(spec.models)}")
    print(f"Constraints: {len(spec.constraints)}")

    # --- 2. Elaborate requirements ---
    print("\n=== Requirement Elaboration ===\n")
    elaborator = RequirementElaborator()
    requirements = elaborator.elaborate(spec)
    print(f"Elaborated {len(requirements)} requirements:")
    for req in requirements[:5]:
        print(f"  [{req.priority}] {req.description[:70]}")

    # --- 3. Generate design ---
    print("\n=== Design Generation ===\n")
    designer = DesignGenerator()
    design = designer.generate(spec, requirements)
    print(f"Components: {len(design.components)}")
    for comp in design.components:
        print(f"  {comp.name}: {comp.description[:60]}")

    # --- 4. Build task graph ---
    print("\n=== Task Graph ===\n")
    factory = TaskFactory()
    graph = factory.build_graph(spec, design)
    print(f"Tasks: {len(graph.tasks)}")
    print(f"Execution order: {graph.execution_order()}")
    for task in graph.tasks:
        deps = f" (depends: {task.depends_on})" if task.depends_on else ""
        print(f"  [{task.id}] {task.description[:50]}{deps}")

    # --- 5. Route to agents ---
    print("\n=== Agent Routing ===\n")
    router = AgentRouter()
    assignments = router.assign(graph)
    for task_id, agent in assignments.items():
        print(f"  Task {task_id} -> {agent}")

    # --- 6. Run the full pipeline ---
    print("\n=== Full Pipeline Run ===\n")
    result = run_pipeline(EXAMPLE_SPEC)
    print(f"Pipeline completed: {result.stages_completed}/{result.stages_total} stages")
    print(f"Duration: {result.duration_seconds:.2f}s")
    if result.errors:
        print(f"Errors: {result.errors}")


if __name__ == "__main__":
    main()
