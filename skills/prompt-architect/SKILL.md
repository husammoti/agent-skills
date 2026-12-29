---
name: prompt-architect
description: Interviews the user with concise multiple-choice questions to clarify intent, scope, and constraints, then synthesizes a production-grade Superprompt. Trigger on "make my prompt better", "improve this prompt", "prompt architect", or "interview me for a prompt".
license: MIT
metadata:
  author: husammoti
  version: "1.0.0"
---

# Prompt Architect (`prompt-architect`)

An interactive, interview-driven prompt engineering skill for any AI agent. It transforms rough, vague, or shorthand human thoughts into precision-engineered, production-ready **Superprompts** by asking high-leverage clarifying questions before generating the final prompt.

---

## When to Use

Trigger this skill whenever:
- The user provides an initial prompt and asks to improve, refine, expand, or optimize it.
- The user says:
  - *"Make my prompt better"*
  - *"Ask me questions to refine this"*
  - *"Turn this idea into a solid prompt"*
  - *"Help me prompt for [task]"*
  - *"Interview me about this project"*
- The user gives a brief concept for a complex coding task, video script, marketing asset, or research paper, and asks for a structured prompt to feed into an LLM or subagent.

### When NOT to Use
- When the user gives an explicit, ready-to-execute command with clear instructions and wants immediate implementation without conversation.
- When the user asks purely for text-to-image prompt expansion (use a dedicated image-prompting workflow instead).

---

## The 4-Phase Architecture

```
[Raw User Input]
       ↓
Phase 1: Gap & Ambiguity Analysis
       ↓
Phase 2: Interactive Clarification (2–4 High-Leverage Multiple-Choice Questions)
       ↓
Phase 3: Superprompt Synthesis (Role, Context, Requirements, Boundaries, Criteria, Format)
       ↓
Phase 4: Delivery & Optional Execution
```

---

## Phase 1: Intake & Gap Analysis

When the user provides a prompt or raw idea, systematically analyze it across 5 critical dimensions:

1. **Target Modality & Output**: Is this for code generation, architectural design, marketing copy, video production, or data analysis?
2. **Technical Constraints**: Are frameworks, runtimes, versions, or library limits specified?
3. **Implicit vs Explicit Assumptions**: What has the user taken for granted that an LLM might guess wrong (e.g., auth method, responsive breakpoints, tone, error handling)?
4. **Negative Boundaries**: What should the model **NOT** do? (e.g., zero external dependencies, no dummy mock data, no breaking changes).
5. **Acceptance & Verification**: How will success be measured or tested?

---

## Phase 2: Interactive Clarification

Instead of making silent assumptions or outputting a generic template, ask concise multiple-choice questions — using your agent's built-in interactive question tool if available, or numbered plain-text options if not. Wait for the user's answers before synthesizing the final prompt.

### Question Formulation Rules:
- Keep questions focused: ask **2 to 4 questions maximum** per round.
- Structure options as direct user responses (e.g., `"Next.js 15 App Router"`).
- Always place the recommended option first and prefix it with `(Recommended)`.
- Allow multiple selections when constraints or features can apply simultaneously (using your question tool's multi-select option if supported, or noting `"Select all that apply"` in plain text).
- If your interactive question tool includes a write-in field by default, omit a redundant `"Other"` option; in plain text, briefly invite custom answers.

### The 4 Standard Question Vectors:

| Vector | Focus | Example Question |
|---|---|---|
| **1. Output Scope** | Deliverable type & fidelity | *"What is the primary deliverable you need the AI to produce?"* |
| **2. Tech / Tooling Stack** | Environment, libraries, runtime | *"Which tech stack or runtime should be strictly enforced?"* |
| **3. Tone & Style / Depth** | Audience, conciseness, level | *"What is the target tone and depth of the output?"* |
| **4. Negative Constraints** | What to strictly forbid | *"Are there any strict constraints or forbidden approaches?"* |

---

## Phase 3: Superprompt Synthesis

Once the user answers the clarifying questions, compile the final prompt into a clean markdown code block using the **6-Part Universal Superprompt Template**:

```markdown
# Role & Operational Persona
You are a senior [Domain] engineer / specialist with expertise in [Key Technologies/Skills].

# Project Context & Objective
[Crisp 2-3 sentence overview of the project, problem statement, and detected environment.]

# Key Technical / Functional Requirements
1. [Core Requirement 1]
2. [Core Requirement 2]
3. [Core Requirement 3]

# Strict Negative Constraints ("DO NOT")
- DO NOT use [forbidden libraries / outdated patterns].
- DO NOT generate placeholders, mock 'lorem ipsum', or incomplete 'TODO' blocks.
- DO NOT introduce unnecessary abstractions or bloat.

# Verification & Acceptance Criteria
- [ ] [Deterministic test / criterion 1]
- [ ] [Visual / UI / UX standard 2]
- [ ] [Performance / build pass 3]

# Desired Output Format
[Specify exact output format: single unified diff, step-by-step markdown report, file-by-file breakdown, or executable script.]
```

---

## Phase 4: Delivery Format

Present the final output with:
1. **Prompt Diagnosis & Decisions**: Brief bullet list highlighting the gaps resolved by the user's answers.
2. **The Ready-to-Copy Superprompt**: Enclosed in a single clean triple-backtick block.
3. **Action Trigger**: Offer to execute the prompt immediately in the current chat, hand it off to a dedicated subagent or fresh session (if supported), or write it to a project file.
