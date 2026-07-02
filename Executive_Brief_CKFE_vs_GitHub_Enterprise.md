# Code Knowledge Fabric Engine
## Executive Brief — Strategic Positioning vs. GitHub Enterprise

---

### The Business Problem

Every enterprise carries decades of legacy systems — COBOL payroll engines, mainframe banking cores, ERP customizations — that **nobody fully understands anymore**. The original architects have retired. The documentation is outdated or nonexistent. Yet these systems process millions of transactions daily and cannot simply be switched off.

When your organization decides to modernize, the first question is always the costliest:
> *"What does this system actually do?"*

Answering that question today requires months of manual effort — senior developers reading old code, workshops with domain experts, consultants writing documents by hand. This is slow, expensive, and error-prone.

---

### What We Built

**Code Knowledge Fabric Engine** is an AI platform that reads your legacy codebase and automatically produces the business documentation your transformation teams need — in hours, not months.

Upload your source code. Within hours, receive:

| Document | What it answers |
|---|---|
| **Business Requirements (BRD)** | What business problems does this system solve? |
| **Functional Requirements (FRD)** | What does the system do, step by step? |
| **Migration Plan** | How do we move this safely to a modern platform? |
| **Technical Design (TDD)** | How is it architected? Where is the risk? |
| **Test Cases** | How do we prove the rewrite works correctly? |
| **Database Analysis** | What data does it own? What are the dependencies? |

Every document is scored by an independent AI reviewer (0–100), improved automatically until quality targets are met, and downloadable as a formal Word document ready for stakeholder review.

---

### GitHub Enterprise Does Not Solve This Problem

GitHub Enterprise (including Copilot) is an exceptional tool for **developers building new software**. It accelerates code writing, automates security scanning, and streamlines pull request reviews.

It is not designed for — and does not address — the challenge of **extracting business knowledge from legacy systems**:

- ❌ Cannot generate a Business Requirements Document from source code
- ❌ Performs poorly on COBOL, RPG, ABAP, and Tandem/TAL — the languages your most critical legacy systems are written in
- ❌ Has no concept of SME feedback, quality scoring, or self-improving document generation
- ❌ Produces no downloadable formal artifacts for business stakeholders

These are not product gaps that GitHub will close — they are simply outside its intended mission.

---

### The Right Investment Strategy

These two tools serve **different teams at different phases** of your modernization program:

```
PHASE 1 — UNDERSTAND          PHASE 2 — BUILD
───────────────────────        ──────────────────────────────
Code Knowledge Fabric Engine   GitHub Enterprise
• Legacy system documentation  • New system development
• BRD / FRD / Migration Plans  • CI/CD, code review, security
• Business & architect teams   • Engineering teams
• Before the rewrite begins    • During and after the rewrite
```

Buying GitHub Enterprise without Code Knowledge Fabric Engine means your developers will build the new system — but your business analysts will still spend 6–12 months manually documenting the old one before they can.

---

### Bottom Line

| | GitHub Enterprise | Code Knowledge Fabric Engine |
|---|---|---|
| **Primary beneficiary** | Software engineers | Business analysts, architects, program managers |
| **Core value** | Build new software faster | Understand legacy software faster |
| **Legacy language support** | Limited | COBOL, ABAP, RPG, TAL, JCL — first class |
| **Formal business documents** | Not applicable | BRD, FRD, TDD, Migration Plan, Test Cases |
| **Modernization ROI** | Reduces build cost | Reduces discovery cost (typically the larger cost) |
| **Redundant if other purchased?** | No | No — different problem, different audience |

**Recommendation:** These are complementary investments. GitHub Enterprise accelerates the build phase. Code Knowledge Fabric Engine compresses the discovery and documentation phase — which, in large legacy programs, routinely consumes 30–40% of the total program budget.

---

*Code Knowledge Fabric Engine — From legacy code to living knowledge, in hours not months.*
