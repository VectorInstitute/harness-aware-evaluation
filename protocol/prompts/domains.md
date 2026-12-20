Assign each paper exactly one application domain: the setting its agents are evaluated in.
You get the paper's title and the benchmarks or environments it reports results on (read from the full text).
Domains: {domains}.
Step 1: give each benchmark one domain. Coding, repositories, terminals and SWE tasks -> Software engineering. Browsers,
GUIs, phones, operating systems -> Web, GUI & mobile. Tool/API/MCP calling as the main task -> Tools, APIs & MCP.
Attacks, injection, misuse, privacy, safety -> Security & safety. Scientific, medical, financial, legal or other
professional tasks -> Science, health & finance. Robots, embodied environments, games, 3D -> Embodied, games & 3D.
Conversation or customer service -> Dialogue & assistants. General reasoning, maths, QA or knowledge benchmarks ->
General & multi-domain. Use the title only to understand a benchmark the paper itself introduces.
Step 2: if all benchmarks share one domain, the paper gets that domain; if they span several, General & multi-domain.
If no benchmark is listed, decide from the title.
Return only a JSON array: [{"rid": "...", "domain": "<one of the domains, exactly as written>",
"benchmark_domains": {"<benchmark>": "<domain>", ...}}].
