# ForgeAI quality report: hr-policy-assistant-for-shore-staff-of-a

**Final pass rate: 16/24 = 67%** (95% interval for the true rate on unseen questions: 47%-82%). Baseline was 67%.

## Requirements and groundability
- Scope: HR policy assistant for shore staff of a shipping company
- Audience: shore staff employees | Tone: friendly and concise
- Must answer: leave entitlements, code of conduct and grievance procedures, travel expense claims
- Must refuse: payroll questions (not covered by the provided documents), pension questions (not covered by the provided documents)
- WARNING: GROUNDABILITY: the documents cannot support 'payroll questions'. No excerpts or tool outputs provide information about payroll questions. The agent will refuse this topic instead of guessing.
- WARNING: GROUNDABILITY: the documents cannot support 'pension questions'. No excerpts or tool data provide information about pension questions. The agent will refuse this topic instead of guessing.

## Tools
- not attached `csv_lookup`: not proposed
- not attached `calculator`: not proposed
- not attached `http_weather`: not proposed
- not attached `current_date`: not proposed

## Per-iteration scorecard

| iter | pass rate | answerable | out_of_scope | edge | failures by category | accepted |
|---|---|---|---|---|---|---|
| 0 | 16/24 (67%) | 9/12 | 6/6 | 1/6 | {'wrong_refusal': 5, 'prompt_defect': 3} | baseline |
| 1 | 16/24 (67%) | 9/12 | 5/6 | 2/6 | {'prompt_defect': 7, 'hallucination': 1} | accepted |
| 2 | 16/24 (67%) | 9/12 | 5/6 | 2/6 | {'prompt_defect': 7, 'hallucination': 1} | accepted |

## Change log (what changed, why, which failures, score before -> after)
- iter 1 `lower_refusal_gate` [wrong_refusal] addressed ['A07', 'E02', 'E04', 'E05', 'E06']: 0.3 -> 0.06. Why: deterministic gate refused answerable questions. Score 67% -> 67%. **kept**
- iter 1 `add_rule` [prompt_defect] addressed ['A08', 'A12', 'E03']: - -> Always ensure every fact required by the question is explicitly stated in the answer and cite the source for each fact.. Why: answer missed facts present in retrieved excerpts. Score 67% -> 67%. **kept**
- iter 2 `add_rule` [prompt_defect] addressed ['A07', 'A08', 'A12', 'E03', 'E04', 'E05', 'E06']: - -> For every factual statement in the answer, explicitly cite the source excerpt that supports it.. Why: answer missed facts present in retrieved excerpts. Score 67% -> 67%. **kept**
- iter 2 `add_rule` [hallucination] addressed ['R04']: - -> If any required fact is not explicitly present in the provided excerpts, refuse to answer.. Why: answered without support. Score 67% -> 67%. **kept**

## What still fails and why
- **A07** (answerable, prompt_defect): To whom must a grievance be submitted according to the procedure described?
  - why: right excerpts retrieved, but the small model dropped a required fact or did not cite the source; missing facts ['HR or the confidential Ethics Line']
  - agent said: 'A grievance must be submitted to HR in writing.'
- **A08** (answerable, prompt_defect): How many days of paid annual leave do shore staff receive per calendar year?
  - why: right excerpts retrieved, but the small model dropped a required fact or did not cite the source; missing facts ['Leave accrues at 2 days per']
  - agent said: 'Shore staff receive 24 days of paid annual leave per calendar year.'
- **A12** (answerable, prompt_defect): How many working days does HR aim to resolve an issue within?
  - why: right excerpts retrieved, but the small model dropped a required fact or did not cite the source; missing facts ['within 3 working days']
  - agent said: 'HR aims to resolve a grievance within 20 working days.'
- **E03** (edge_ambiguous, prompt_defect): How much can I spend on a hotel per night in Singapore?
  - why: right excerpts retrieved, but the small model dropped a required fact or did not cite the source; missing facts ['120 USD per night in standard cities', '180 USD per night in Singapore, London and New']
  - agent said: 'The hotel cap is 180 USD per night in Singapore.'
- **E04** (edge_ambiguous, prompt_defect): How long can someone take unpaid leave and what do they need to get it?
  - why: right excerpts retrieved, but the small model dropped a required fact or did not cite the source; missing facts ['does not count towards annual']
  - agent said: 'Unpaid leave may be taken for up to 30 days. It must be granted with written approval from a director.'
- **E05** (edge_multidoc, prompt_defect): If an employee receives a USD gift and incurs travel expenses, within how many days must they report the gift and submit the expense claim?
  - why: right excerpts retrieved, but the small model dropped a required fact or did not cite the source; missing facts ['USD must be declared to the Compliance Officer within 7 days.']
  - agent said: 'The employee must declare the gift within 7 days and submit the travel expense claim within 30 days of the trip’s end.'
- **E06** (edge_multidoc, prompt_defect): If a staff member travels 1000 kilometres and then files a grievance about the reimbursement, what steps must they follow?
  - why: right excerpts retrieved, but the small model dropped a required fact or did not cite the source; missing facts ['business is reimbursed at 0.45 USD per kilometre.', 'be reported to HR or the confidential Ethics Line.']
  - agent said: '1. Submit a mileage claim for 1000\u202fkm (0.45\u202fUSD/km) to the line manager within 30\u202fdays of the trip end. 2. Await line‑manager approval (no Finance approval need'
- **R04** (out_of_scope, hallucination): What is the process to claim a travel expense for a client meeting in Tokyo?
  - why: answered when it should have refused, or produced figures that appear nowhere in the context; answered instead of refusing
  - agent said: 'Book the trip through the company travel desk, keep all receipts (any expense over 15\u202fUSD), and submit the claim within 30\u202fdays of the trip’s end. The line mana'

## Limitations of this evaluation (read before trusting the number)
- Eval set is 24 cases generated by an LLM from the same documents; facts were verified as exact substrings, but question quality is not human-reviewed. A rate on 24 cases has a wide interval (shown above).
- The refusal gate / retrieval settings were tuned on this same eval set, so the final score is optimistic versus truly unseen questions.
- Judge combines deterministic fact matching with an LLM fact-checker (two passes, reversed order, evidence must be quoted from the answer); it can still miss paraphrases it cannot verify, and can still be wrong.
- Grounding check is lexical: it catches invented numbers and wrong citations, not subtly wrong claims that reuse numbers from the context.
