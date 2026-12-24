# Posting a review

Only when the user asks, never on the user's own PR, and only after the user approves the exact text.

## Shape

One review, so the author gets one notification:

- Body: the verdict, the Nits, the Tests list, the description notes, the CI and battle summary, and the Skipped list, as section 6 of the skill orders them.
- One inline comment per Important finding, on the line of the change, starting `**🔴 Important: <title>**`, then the evidence.
- Event `COMMENT`, unless the user's own message says approve or request changes.

No line names an agent or a tool, and nothing says the review was generated.

## Command

Write the payload to the work folder, show it, ask, then post:

```json
{
  "commit_id": "<head sha>",
  "event": "COMMENT",
  "body": "<body>",
  "comments": [
    {"path": "<file>", "line": <line in the new file>, "side": "RIGHT", "body": "**🔴 Important: <title>**\n\n<evidence>"}
  ]
}
```

```bash
gh api -X POST repos/datazip-inc/<repo>/pulls/<n>/reviews --input <payload.json>
```

An inline comment's line must be part of the diff; a finding on an unchanged line goes in the body with its `file:line`.
After posting, show the review link. Never resolve a thread; the author's replies are read in the next round.
