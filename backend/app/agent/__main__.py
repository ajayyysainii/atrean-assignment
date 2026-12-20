"""CLI for manual checks:  uv run python -m app.agent "question" [--model M] [--prompt v1|v2]"""

import argparse

from app.agent.loop import ask

parser = argparse.ArgumentParser(description="Ask the portfolio agent a question.")
parser.add_argument("question")
parser.add_argument("--model")
parser.add_argument("--prompt", dest="prompt_version")
args = parser.parse_args()
print(ask(args.question, args.model, args.prompt_version).model_dump_json(indent=2))
