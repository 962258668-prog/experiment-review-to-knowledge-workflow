---
name: skilltopo-router
description: Route, validate, evaluate, and map Codex skills with the external skilltopo CLI or Python package. Use when the user asks which skill should handle a request, wants to diagnose skill triggering or misrouting, wants to audit a skills directory, wants to build a skill workflow/topology, or explicitly mentions skilltopo, skill routing, skill recommendation, skill graph, or skill metadata validation.
metadata:
  skilltopo:
    keywords:
      - skilltopo
      - skill routing
      - skill recommendation
      - skill graph
      - skill topology
      - skill validation
      - skill metadata
      - 技能路由
      - 技能推荐
      - 技能拓扑
      - 技能校验
      - skill诊断
    aliases:
      - skill router
      - Codex skill router
      - skilltopo router
    priority: 0.9
    risk_level: low
---

# Skilltopo Router

Use this skill as a thin Codex wrapper around `skilltopo`. It does not make Codex route every user prompt through skilltopo automatically; it gives Codex a reliable procedure for invoking skilltopo when the user asks for skill selection, skill-library diagnosis, validation, evaluation, or workflow/topology mapping.

## Core Workflow

1. Identify the target skills directory. Prefer the user-provided path. If absent, check `$env:CODEX_HOME\skills`, then `$HOME\.codex\skills`.
2. Check whether `skilltopo` is available by running `scripts/run-skilltopo.ps1 --help` or `Get-Command skilltopo`.
3. If it is missing, tell the user to install it from the repository with `pip install -e .` after cloning or downloading `https://github.com/nightboy87/skilltopo`. Do not pretend this skill embeds the package.
4. Run the smallest command that answers the user's request.
5. Summarize the result in terms of action: which skill to use, why it matched, confidence or caveats if available, and any metadata fixes needed.

## Common Commands

Recommend a skill for a prompt:

```powershell
scripts/run-skilltopo.ps1 recommend "用户问题" --skills "${CODEX_SKILLS_ROOT}" --json
```

Validate a skills directory:

```powershell
scripts/run-skilltopo.ps1 validate "${CODEX_SKILLS_ROOT}" --json
```

Recommend a workflow or skill chain:

```powershell
scripts/run-skilltopo.ps1 workflow "读论文并整理成知识卡片" --skills "${CODEX_SKILLS_ROOT}" --json
```

Export or inspect a skill graph/topology:

```powershell
scripts/run-skilltopo.ps1 graph "${CODEX_SKILLS_ROOT}" --json
```

## Interpretation Rules

- Treat skilltopo output as routing evidence, not as an absolute command. If the top recommendation conflicts with the user's explicit request or Codex's available skill metadata, explain the mismatch.
- For high-risk actions or ambiguous matches, present the top candidates and ask the user before executing a destructive or externally visible workflow.
- When diagnosing routing quality, inspect each affected skill's frontmatter `name` and `description` first, because Codex uses those fields for triggering.
- Recommend metadata changes before recommending large rewrites. Better descriptions, keywords, negative keywords, and workflow edges often fix routing problems.
- Remember that installing this Codex skill does not automatically intercept every prompt. Automatic first-pass routing requires a separate agent wrapper, plugin runtime, or application-level integration.