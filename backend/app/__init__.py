import os

# Use LiteLLM's bundled price list instead of downloading it at import time:
# faster startup, works offline, and costs are reproducible across runs.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
