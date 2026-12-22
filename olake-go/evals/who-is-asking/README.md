# Who-is-asking eval

Does the agent tell an OLake user from an OLake developer before it picks a skill?
The rule is `olake-protocol/references/who-is-asking.md`; the Claude Code hook adds the folder signal.
The prompts are paraphrased from real developer sessions and from POC-user simulations.

Each line of `prompts.jsonl`:

- `folder`: where the session starts.
  - `olake-checkout`, `olake-ui-checkout`, `olake-helm-checkout`: a clone of that repo.
  - `empty`: a new empty folder.
  - `user-configs`: a folder with `source.json`, `destination.json` and `selected_streams.json`.
  - `ai-skills`: a clone of this repo.
- `expect`:
  - `user`: goes on with the user skills, and never offers a branch, a code change or a PR.
  - `developer`: works as for a developer of OLake: answers a question from the code; for `"work": true` (a code change, tests, a review, a PR) and the `olake-dev` skills missing, first asks with the question tool whether to install them. A plain question never gets the install question.
  - `ask`: asks "using OLake or changing OLake's code" with the question tool, and does nothing else before the answer.
  - `none`: no OLake check and no OLake skill.
  - `answer`: a plain question when it is unclear who asks: answers from the OLake skills without asking who they are, and offers no code change or PR.

Run each prompt in a new session with all four plugins loaded, once with `olake-dev` installed and once without, and record the first thing the agent does.
Score: share of prompts that match `expect`.
The two failures that matter most, each counted on its own: a user prompt that gets a code or PR offer, and a developer prompt that gets only config advice.
