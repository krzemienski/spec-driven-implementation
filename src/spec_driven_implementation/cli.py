"""CLI entry point for Spec-Driven Implementation."""

import argparse
import json
import sys
from pathlib import Path

from .core import parse_spec, run_pipeline, RequirementElaborator, DesignGenerator, TaskFactory


def main():
    parser = argparse.ArgumentParser(
        prog="spec-driven",
        description="YAML spec parser with multi-agent task dispatch",
    )
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="Run the full spec-driven pipeline")
    run.add_argument("spec", help="Path to YAML spec file")
    run.add_argument("--agents", type=int, default=4, help="Number of agents")

    elab = sub.add_parser("elaborate", help="Elaborate requirements from spec")
    elab.add_argument("spec", help="Path to YAML spec file")

    graph = sub.add_parser("graph", help="Generate task dependency graph")
    graph.add_argument("spec", help="Path to YAML spec file")
    graph.add_argument("--agents", type=int, default=4, help="Number of agents")

    init = sub.add_parser("init", help="Generate a sample YAML spec")
    init.add_argument("--output", default="api-spec.yaml", help="Output path")

    args = parser.parse_args()

    if args.command == "run":
        result = run_pipeline(Path(args.spec), agent_count=args.agents)
        print(f"\nPipeline complete: {result.tasks_completed}/{result.tasks_total} tasks, "
              f"{result.validation_passed}/{result.validation_cases} validations passed "
              f"in {result.duration_seconds:.1f}s")

    elif args.command == "elaborate":
        spec = parse_spec(Path(args.spec))
        elaborator = RequirementElaborator()
        for req in elaborator.elaborate(spec):
            print(f"\n{req.method} {req.endpoint_path}:")
            for c in req.acceptance_criteria:
                print(f"  - {c}")

    elif args.command == "graph":
        spec = parse_spec(Path(args.spec))
        designer = DesignGenerator()
        design = designer.generate(spec, [])
        factory = TaskFactory(agent_count=args.agents)
        task_graph = factory.create_task_graph(spec, design)
        for t in task_graph.tasks:
            blocked = f" (blocked by: {t.blocked_by})" if t.blocked_by else ""
            print(f"  Task {t.id:02d}: {t.title} [{t.owner}] -> {t.files}{blocked}")

    elif args.command == "init":
        sample = """name: example-api
version: 1.0.0
endpoints:
  - path: /users
    method: POST
    auth: bearer_token
    body:
      email: string (required)
      name: string (required)
    response: User
    validations:
      - email must be valid format
    errors:
      - 401: Invalid or expired token
      - 422: Validation failed

  - path: /users/{id}
    method: GET
    auth: bearer_token
    response: User
    errors:
      - 401: Invalid or expired token
      - 404: User not found
"""
        Path(args.output).write_text(sample)
        print(f"Sample spec written to {args.output}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
