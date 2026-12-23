"""
run_cli.py - Run the pipeline from the terminal (no API, no interface). Useful for testing.
  python run_cli.py stories/hdidan.txt --agent-only     -> only our story agent (characters + scenes)
  python run_cli.py stories/hdidan.txt                  -> full film from a tale
  python run_cli.py --project ab12cd34 --step images    -> re-run one step of a project
"""
import argparse
import sys
from pathlib import Path

import pipeline

if hasattr(sys.stdout, "reconfigure"):          # show Arabic text correctly in the Windows terminal
    sys.stdout.reconfigure(encoding="utf-8")


def show(fraction, message):
    print(f"[{fraction * 100:5.1f}%] {message}")


parser = argparse.ArgumentParser(description="Hikaya AI - Moroccan tale to cartoon")
parser.add_argument("tale_file", nargs="?", help="path to a .txt tale")
parser.add_argument("--project", help="existing project id")
parser.add_argument("--step", choices=pipeline.STEPS, help="run only this step")
parser.add_argument("--agent-only", action="store_true", help="run only the agents (characters, story, director)")
args = parser.parse_args()

if args.project:
    project_id = args.project
elif args.tale_file:
    project_id = pipeline.new_project(Path(args.tale_file).read_text(encoding="utf-8"))
else:
    parser.error("give a tale file or --project")

print(f"Project: {project_id}  (folder: outputs/{project_id})")
if args.agent_only:
    for step in ("characters", "story", "direct"):
        pipeline.run_step(project_id, step, show, force=True)
    print(f"Done. Open outputs/{project_id}/scenes.json and outputs/{project_id}/director_report.json")
elif args.step:
    pipeline.run_step(project_id, args.step, show, force=True)
else:
    print("Video:", pipeline.run_all(project_id, show))
