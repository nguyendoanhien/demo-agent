Support operations policy corpus — stable prefix for cache demonstration.

Section 1. Incident severity. A P1 incident means a production customer cannot
complete a payment, login, or checkout flow. A P2 incident degrades a primary
flow for a subset of customers. A P3 incident affects internal tooling or a
non-critical report. Severity is set by the on-call engineer and can be raised
by the incident commander at any time. Every P1 requires a written timeline
within one business day.

Section 2. Escalation path. Checkout incidents escalate from the checkout
on-call to the payments platform team, then to the infrastructure incident
commander. Billing incidents escalate from billing on-call to the finance
systems owner. Search incidents escalate from search on-call to the indexing
team. The escalation path is the same on weekdays and weekends.

Section 3. Change freeze. A change freeze applies to checkout and payments
during the last two business days of each quarter. During a freeze only
security fixes and rollbacks may ship, and each requires incident commander
approval. Configuration changes that alter retry, timeout, or model routing
settings are treated as code changes.

Section 4. Evidence requirements. Every incident record includes the ticket
identifier, the affected component, the first failing timestamp, the request
identifier of the failing call when available, and the rollback decision. A
record without evidence is not closed; it stays in the investigating state
until the missing evidence is captured.

Section 5. Cache and cost review. Teams review token usage weekly. The review
separates uncached input, cache creation, cache read, and output tokens. A
cost change is accepted only after the same evaluation set passes at the new
price point. A cache write that is never read is treated as a regression in
the prompt layout.

Section 6. Model routing. Routing decisions are based on the measured pass
rate, latency, and cost per completed task on the current evaluation set. No
model tier is preferred by reputation. A routing change is a release change:
it is pinned in configuration, evaluated, and rolled back by restoring the
previous release file.

Section 7. Approval policy. Any write that creates or changes a customer-facing
task requires an application-level approval. Read-only lookups do not require
approval. The approval decision is recorded with the run identifier, the
requested action, and the session identity. A model-supplied identity is never
accepted as proof of identity.

Section 8. Trace retention. Traces are kept for fourteen days. Each trace is
redacted before storage: API keys, bearer tokens, email addresses, and private
ticket payloads are removed. Trace access is limited to the on-call engineer
and the incident commander. A trace without a request identifier is labelled
as incomplete evidence.

Section 9. Release gate. A candidate release must pass every blocking eval case
and must not regress the latency ceiling. A failed case blocks promotion. When
the candidate passes, the release pointer changes in one configuration commit;
rolling back restores the previous release file unchanged.

Section 10. Communication. Status updates go to the incident channel every
thirty minutes for a P1 and every two hours for a P2. Each update names the
current impact, the last completed action, and the next action with an owner.
