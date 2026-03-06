# Spec-Driven Implementation

> A single YAML spec file spawns multiple agents and builds a complete API with zero human intervention.

Submit a YAML specification at 9:14 AM, get 6 working API endpoints at 10:01 AM. The ralph-specum pipeline parses structured YAML specs, elaborates requirements, generates a design, decomposes into a dependency-aware task graph, routes tasks to parallel agents, and validates the output against acceptance tests derived from the original spec. 23 tasks, 8 agents, 47 minutes, 100% acceptance test pass rate.

## Architecture

```mermaid
graph TD
    S[YAML Spec] --> RE[Requirement<br/>Elaborator]
    RE --> DG[Design<br/>Generator]
    DG --> TF[Task<br/>Factory]
    TF --> A1[Agent 1<br/>Models]
    TF --> A2[Agent 2<br/>Auth]
    TF --> A3[Agent 3<br/>Handlers]
    TF --> A4[Agent 4<br/>Validation]
    TF --> A5[Agent 5-8<br/>...]
    A1 --> V[Validator]
    A2 --> V
    A3 --> V
    A4 --> V
    A5 --> V
    V -->|Pass| D[Deploy]
    V -->|Fail| TF
```

## Quick Start

```bash
pip install -e .
spec-driven run api-spec.yaml --output ./generated
```

## Usage

Define a spec:

```yaml
# api-spec.yaml
name: session-management-api
version: 1.0.0
endpoints:
  - path: /sessions
    method: POST
    auth: bearer_token
    body:
      workspace_id: string (required)
      agent_type: enum[planner, executor, reviewer]
    response: Session
    validations:
      - workspace_id must exist in workspaces table
    errors:
      - 401: Invalid or expired token
      - 404: Workspace not found
      - 422: Validation failed
```

Run the pipeline:

```python
from spec_driven_implementation.core import SpecPipeline

pipeline = SpecPipeline()
result = pipeline.run("api-spec.yaml")

print(f"Tasks: {result.task_count}")
print(f"Agents: {result.agent_count}")
print(f"Acceptance tests: {result.tests_passed}/{result.tests_total}")
```

## From the Blog

This is the companion repo for [Agentic Development #14: One YAML File Spawned 8 Agents and Built a Complete API](https://agenticdevelopment.com/posts/post-14-spec-driven-development).

## License

MIT
