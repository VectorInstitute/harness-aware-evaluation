# Table A: harness categories (preview)

Codebook 13f9eb258f0e. Varied = studies whose mechanism list or result comparisons are coded to the category; Kept fixed = studies that use it without varying it. Accuracy change = median over studies of each study's median difference in task success (percentage points, same model), from the comparisons coded to that category (n/Varied). Cost change = median over studies of each study's median cost ratio, as a relative change (n = studies reporting cost). '–' = fewer than 3 studies. 7 studies test no harness category.

| Component | Category | What it is | Varied | Kept fixed | Accuracy change | Cost change |
|---|---|---|---:|---:|---|---|
| Context & memory | Summarisation / compaction | Rewrite old context into a summary | 37 | 24 | +0.0 (25/37) | −7% (12) |
|  | Truncation / windowing / context size | Cut or window the context without rewriting | 31 | 29 | +1.4 (19/31) | −5% (10) |
|  | Retrieval | Fetch relevant documents on demand (RAG) | 44 | 9 | +1.9 (29/44) | −1% (9) |
|  | Persistent / experiential memory | Carry lessons or memories across tasks | 63 | 6 | +1.4 (47/63) | +0% (20) |
|  | Working state within a task | Keep explicit notes or state within a task | 31 | 24 | +1.0 (17/31) | −27% (4) |
|  | Context assembly / reuse | Choose and order what goes into the context | 39 | 20 | +2.0 (20/39) | −3% (8) |
| Tool interfaces | Action space / tool set | Which tools or actions the agent has | 46 | 61 | +3.3 (22/46) | +162% (8) |
|  | Tool design / action format | How tools are described, called and parsed | 20 | 32 | +2.5 (8/20) | +2% (3) |
|  | Search and web access | Web or document search tools | 6 | 16 | +16.9 (4/6) | – |
|  | Integration protocols / external services | How tools are connected (MCP, APIs, wrappers) | 4 | 22 | +12.0 (3/4) | – |
| Planning & execution | Control loop / workflow | Overall loop (ReAct, plan-then-act, pipelines) | 43 | 52 | +0.5 (25/43) | −11% (7) |
|  | Search / lookahead | Explore alternatives before acting (tree search) | 12 | 2 | +4.1 (7/12) | – |
|  | Budgets and stopping | Step, time, token or cost limits; stopping rules | 47 | 114 | +2.2 (22/47) | +92% (11) |
|  | Decomposition / replanning | Split the task into subtasks; replan | 25 | 8 | +0.2 (12/25) | +70% (3) |
| Coordination | Single vs multi-agent / team size | One agent vs several; how many | 17 | 5 | +1.5 (10/17) | −1% (4) |
|  | Roles and topology | Agent roles and who talks to whom | 48 | 16 | +0.4 (27/48) | +50% (9) |
|  | Debate / voting / ensembles | Combine several answers (debate, voting) | 22 | 5 | +1.6 (17/22) | −20% (5) |
|  | Routing and delegation | Route each step to a model or agent | 23 | 7 | +1.0 (14/23) | −7% (6) |
| Verification & recovery | Self-reflection / self-correction | The agent checks its own output | 35 | 12 | +0.1 (22/35) | −39% (5) |
|  | Execution and test feedback | Check by running tests, code or the environment | 35 | 32 | +5.9 (20/35) | +21% (9) |
|  | External verifiers / judges | A separate model or reviewer checks | 34 | 14 | +0.7 (25/34) | +39% (10) |
|  | Candidate selection | Generate several candidates, pick one | 19 | 2 | +1.8 (11/19) | – |
|  | Error handling / recovery | Retry, roll back or recover without a new check | 22 | 32 | −1.1 (12/22) | – |
| Guardrails & permissions | Sandboxing / isolation | Run the agent in a sandbox or container | 1 | 41 | – | – |
|  | Access control / approvals | Limit what the agent may do; approvals | 7 | 28 | – | – |
|  | Runtime monitors / filters | Monitor or filter actions while the agent runs | 19 | 15 | +2.0 (8/19) | – |
|  | Evaluation-integrity safeguards | Keep the evaluation valid (hidden tests, no leaks) | 3 | 19 | – | – |
| Prompts & instructions | Instruction and policy design | Wording of system prompts and task instructions | 44 | 78 | +3.0 (18/44) | +14% (4) |
|  | Examples and reasoning prompts | Few-shot examples or reasoning prompts | 29 | 11 | +0.8 (25/29) | −32% (6) |
|  | Skills / instruction files / documentation | Reusable instruction files (SKILL.md, AGENTS.md, docs) | 17 | 12 | +7.5 (9/17) | −8% (5) |
|  | Automatically optimised prompts | Prompts rewritten by an automatic procedure | 19 | 0 | +3.8 (12/19) | +29% (3) |
| Whole harness | Existing harnesses compared | Existing harnesses compared with each other | 78 | 8 | +0.2 (47/78) | +4% (18) |
|  | Proposed harness vs baselines | A new harness compared with existing ones | 55 | 0 | +8.5 (36/55) | +37% (13) |
|  | Automatically generated / evolving harnesses | Harnesses found by automatic search or evolution | 33 | 1 | +4.4 (27/33) | −36% (10) |
|  | Fixed harness used as the evaluation setup | One named harness used as the fixed setup | 6 | 29 | – | – |
