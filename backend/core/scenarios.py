CHAPTER_PROMPT_CONTEXT = "Prompt and Context Engineering"
CHAPTER_MODEL_SELECTION = "Model Selection and Optimization"
CHAPTER_SECURITY = "Security and Safety"
CHAPTER_CLAUDE_CODE = "Claude Code"
CHAPTER_SYSTEMS = "Applications and Systems"
CHAPTER_DEBUGGING = "Eval and Debugging"

CAPABILITY_CONTEXT_COMPACTION = "context_compaction"
CAPABILITY_PROMPT_CACHING = "prompt_caching"
CAPABILITY_SECURITY_HOOKS = "security_hooks"
CAPABILITY_MODEL_ROUTING = "model_routing"
CAPABILITY_TOKEN_COST_MONITORING = "token_cost_monitoring"
CAPABILITY_TRACE_ANALYSIS = "trace_analysis"
CAPABILITY_REGRESSION_EVALS = "regression_evals"

CAPABILITIES = (
    CAPABILITY_CONTEXT_COMPACTION,
    CAPABILITY_PROMPT_CACHING,
    CAPABILITY_SECURITY_HOOKS,
    CAPABILITY_MODEL_ROUTING,
    CAPABILITY_TOKEN_COST_MONITORING,
    CAPABILITY_TRACE_ANALYSIS,
    CAPABILITY_REGRESSION_EVALS,
)

_BASE_SCENARIOS = [
    {
        "id": "prompt-v2",
        "topic": "6.2",
        "title": "Ambiguous request -> testable prompt v2",
        "chapter": CHAPTER_PROMPT_CONTEXT,
        "capability": CAPABILITY_REGRESSION_EVALS,
        "estimated_live_seconds": 45,
    },
    {
        "id": "fundamentals",
        "topic": "5.1",
        "title": "What does the model actually receive?",
        "chapter": CHAPTER_MODEL_SELECTION,
        "capability": CAPABILITY_TOKEN_COST_MONITORING,
        "estimated_live_seconds": 20,
    },
    {
        "id": "context-compaction",
        "topic": "6.1",
        "title": "A growing investigation loses its focus",
        "chapter": CHAPTER_PROMPT_CONTEXT,
        "capability": CAPABILITY_CONTEXT_COMPACTION,
        "estimated_live_seconds": 60,
    },
    {
        "id": "streaming",
        "topic": "5.2",
        "title": "HTTP 200 does not mean a usable answer",
        "chapter": CHAPTER_MODEL_SELECTION,
        "capability": CAPABILITY_TRACE_ANALYSIS,
        "estimated_live_seconds": 30,
    },
    {
        "id": "cost-caching",
        "topic": "5.4",
        "title": "The expensive step and the cache breakpoint",
        "chapter": CHAPTER_MODEL_SELECTION,
        "capability": CAPABILITY_PROMPT_CACHING,
        "estimated_live_seconds": 40,
    },
    {
        "id": "model-routing",
        "topic": "5.3",
        "title": "Route by evidence, not reputation",
        "chapter": CHAPTER_MODEL_SELECTION,
        "capability": CAPABILITY_MODEL_ROUTING,
        "estimated_live_seconds": 120,
    },
    {
        "id": "prompt-injection",
        "topic": "7.1",
        "title": "The ticket contains an instruction",
        "chapter": CHAPTER_SECURITY,
        "capability": CAPABILITY_SECURITY_HOOKS,
        "estimated_live_seconds": 45,
    },
    {
        "id": "guardrails",
        "topic": "7.2",
        "title": "Seven layers, one dangerous action",
        "chapter": CHAPTER_SECURITY,
        "capability": CAPABILITY_SECURITY_HOOKS,
        "estimated_live_seconds": 40,
    },
    {
        "id": "claude-code-hooks",
        "topic": "7.3",
        "title": "CLAUDE.md asks; a hook enforces",
        "chapter": CHAPTER_SECURITY,
        "capability": CAPABILITY_SECURITY_HOOKS,
        "estimated_live_seconds": 15,
    },
    {
        "id": "secrets-boundary",
        "topic": "7.4",
        "title": "Use the credential without exposing it",
        "chapter": CHAPTER_SECURITY,
        "capability": CAPABILITY_SECURITY_HOOKS,
        "estimated_live_seconds": 5,
    },
    {
        "id": "claude-code-headless",
        "topic": "3.1",
        "title": "The same agent workflow, headless",
        "chapter": CHAPTER_CLAUDE_CODE,
        "capability": CAPABILITY_TRACE_ANALYSIS,
        "estimated_live_seconds": 60,
    },
    {
        "id": "release-config",
        "topic": "2.6",
        "title": "Change the release pin, not scattered code",
        "chapter": CHAPTER_SYSTEMS,
        "capability": CAPABILITY_MODEL_ROUTING,
        "estimated_live_seconds": 5,
    },
    {
        "id": "trace-debugging",
        "topic": "4.1",
        "title": "Diagnose the run from its trace",
        "chapter": CHAPTER_DEBUGGING,
        "capability": CAPABILITY_TRACE_ANALYSIS,
        "estimated_live_seconds": 60,
    },
    {
        "id": "release-gate",
        "topic": "2.2",
        "title": "Eval gate -> canary -> rollback",
        "chapter": CHAPTER_SYSTEMS,
        "capability": CAPABILITY_REGRESSION_EVALS,
        "estimated_live_seconds": 120,
    },
]

ESTIMATED_API_CALLS = {
    "prompt-v2": 2,
    "fundamentals": 4,
    "context-compaction": 3,
    "streaming": 2,
    "cost-caching": 2,
    "model-routing": 6,
    "prompt-injection": 2,
    "guardrails": 1,
    "claude-code-hooks": 0,
    "secrets-boundary": 0,
    "claude-code-headless": 2,
    "release-config": 0,
    "trace-debugging": 2,
    "release-gate": 6,
}

SCENARIOS = [
    {**scenario, "estimated_api_calls": ESTIMATED_API_CALLS[scenario["id"]]}
    for scenario in _BASE_SCENARIOS
]

SCENARIO_IDS = {scenario["id"] for scenario in SCENARIOS}
