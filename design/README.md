# Choosing and switching harnesses in Kiro Crew

> Working notes on a personal fork. This is not an official Kiro Crew document, and the maintainers have not agreed to anything here.

**Status on 25 December 2026:** research is running. Nothing here is decided until the research and the critical reviews are done.

A *harness* is the agent program that runs a chat, such as Kiro Agent, Claude Code or Codex. Kiro Crew can run several, but ordinary chats all follow one default. This work asks how people and agents should choose a harness, whether a running chat should ever move to another one, and which settings each harness should keep for itself. The main finding so far is that moving a chat seems to cost knowledge more than tokens.

## What we are trying to fix, and for whom

- **People with several harnesses** cannot choose one when they open a chat. They change the default for every chat, or set up a separate Bot.
- **People who reach a usage limit** cannot move just that chat to a harness that still has room.
- **Agents that hand out work** can [choose a harness for a sub-agent](https://github.com/kirodotdev/KiroCrew/pull/18150). For a full session, the choice is [behind a preview](https://github.com/kirodotdev/KiroCrew/pull/33659) that is off by default.
- **People with one harness** should notice no change.

## What we have learned so far

*Checked* means read in the code or on GitHub on 25 December 2026, at upstream commit [`8a23ec85c7`](https://github.com/kirodotdev/KiroCrew/tree/8a23ec85c7874ace6f8bb3cee14e70268e997c08). We have not run any of it yet.

| What we found | State |
|---|---|
| A Bot's chat already moves when its harness changes, and its recent messages go with it ([#25485](https://github.com/kirodotdev/KiroCrew/pull/25485), [#54262](https://github.com/kirodotdev/KiroCrew/pull/54262)). | Checked |
| A move copies the newest messages, [up to 80,000 characters](https://github.com/kirodotdev/KiroCrew/blob/8a23ec85c7874ace6f8bb3cee14e70268e997c08/src/kiro_crew/context_assembly/replay.py#L328-L330) or about 20,000 tokens. [Smaller models get less](https://github.com/kirodotdev/KiroCrew/blob/8a23ec85c7874ace6f8bb3cee14e70268e997c08/src/kiro_crew/context_assembly/replay.py#L649-L659), down to a fifth of that. The newest message always goes in full. | Checked |
| Tool calls, tool results and reasoning are [not copied](https://github.com/kirodotdev/KiroCrew/blob/8a23ec85c7874ace6f8bb3cee14e70268e997c08/src/kiro_crew/context_assembly/replay.py#L23-L35), and neither are images. | Checked |
| A usage limit on one harness also [pauses background work on the others](https://github.com/kirodotdev/KiroCrew/blob/8a23ec85c7874ace6f8bb3cee14e70268e997c08/src/kiro_crew/usage_limit_pause.py#L37-L39) until it resets. | Checked |
| Agents can ask [how much of the Kiro account is used](https://github.com/kirodotdev/KiroCrew/blob/8a23ec85c7874ace6f8bb3cee14e70268e997c08/src/kiro_crew/diagnose_probes.py#L972). We found nothing like it for Codex or Claude. | Checked |
| Another project, T3 Code, also [moves chats between providers](https://github.com/pingdotgg/t3code/blob/f8e38a8de7cde3c849f4cb7e624a7149ea5710ee/docs/user/portable-handoffs.md). It sends up to 16,000 tokens by default, and the agent can look up the rest. | Checked in its documentation |
| How well an agent carries on after a move. | Not yet checked |
| Whether hooks, tool limits and approval rules still apply on the next harness. | Not yet checked |
| Whether moving after a long break costs no more than staying, because the first harness must read the whole chat again. | Not yet checked |

### What a chat keeps and loses in a move today

The person still sees the whole chat. The diagram shows what the next harness gets.

```mermaid
flowchart LR
    accTitle: What a chat keeps and loses when it moves to another harness today
    accDescr: The newest messages, up to a size limit, go to a new session on the next harness. Older messages, tool calls and results, reasoning and images do not. The first harness's own session is not reused, so moving back is another move.
    A["Chat on harness A"] --> M{"Move"}
    M -->|"kept"| K["Newest messages,<br/>up to a size limit"]
    K --> B["New session<br/>on harness B"]
    M -->|"not passed on"| L["Older messages<br/>Tool calls and results<br/>Reasoning<br/>Images"]
    M -->|"not reused"| S["Harness A's own session"]
```

### Four assumptions that look wrong

1. **"Moving a long chat is expensive."** The copy has a size limit, so past that point a longer chat adds no tokens to it. It only loses more. When upstream [measured a similar trim](https://github.com/kirodotdev/KiroCrew/blob/8a23ec85c7874ace6f8bb3cee14e70268e997c08/docs/request-for-change/rfc-worker-context-cap.md#31-what-leaves-the-context) on one machine, tool calls, their output and reasoning made up 83% of what was dropped, and conversation text 3%. *The limit is checked. The effect on real work is not.*
2. **"Chat length tells you when to move."** How much the work depends on tool results probably matters more. *Not yet checked.*
3. **"Each harness has its own limit."** A [proposal for the protocol that harnesses speak](https://agentclientprotocol.com/rfds/quotas-and-limits) says a limit belongs to the account. Two harnesses on one account may run out together. *The proposal is checked. Real accounts are not.*
4. **"An agent can know when a limit will run out."** The same proposal reports how much is used and when it resets, not when it will run out. Any forecast would be our own guess. *Checked.*

## Three directions

None is chosen. Each one adds to the one before it.

| Direction | How it works | What it gives up |
|---|---|---|
| **A. Never move a chat** | Choose the harness when the chat starts. To change, open a new chat with a good brief. | Carrying on in the same chat. Someone has to write the brief. |
| **B. A person can move a chat** | One click, after a plain notice of what will be lost and who will receive the conversation. | Moves while nobody is there. Tool results and older messages still stay behind. |
| **C. Agents and automatic switching too** | An agent, or a rule at a usage limit, can move a chat. | Simplicity, and a person's say each time a conversation goes to another vendor. It is also the furthest from what upstream has said so far. |

## Settings for each harness

**The problem.** There is one default [model](https://github.com/kirodotdev/KiroCrew/blob/8a23ec85c7874ace6f8bb3cee14e70268e997c08/src/kiro_crew/config/sections_agent.py#L112) and one default [effort](https://github.com/kirodotdev/KiroCrew/blob/8a23ec85c7874ace6f8bb3cee14e70268e997c08/src/kiro_crew/config/sections_agent.py#L216) for the whole install, but models belong to a harness. After a change of harness, Kiro Crew [skips a saved model that only another harness has](https://github.com/kirodotdev/KiroCrew/pull/11930). Saving a new one replaces the old one. *Checked.*

**The leading idea, not decided.** Each harness keeps its own default model and effort. A model chosen for one chat or one Bot still wins, as today. Approval and sandbox settings stay as they are. We are also checking which other global settings should work this way.

## What we are least sure of

- **Whether copying part of a chat beats a clean start.** Upstream's draft proposal prefers a clean start. We have measured neither.
- **Automatic switching.** Its best argument is work that continues overnight. Its weakest point is that a conversation goes to another vendor with nobody there to agree.
- **Agents judging when a move is worth it.** We have no evidence yet that they can.
- **Settings for each harness.** The weakest argument is the time saved: choosing a model again takes seconds. We do not know how many people switch often enough to care.

## What upstream has said so far

If a link opens a long pull request without stopping at the comment, search the page for the words in quotes.

- **A harness for each chat** is an [open request](https://github.com/kirodotdev/KiroCrew/issues/13892) with 17 thumbs-up. The project [designs features like this itself](https://github.com/kirodotdev/KiroCrew/issues/13892#issuecomment-6053869180), will not merge an outside pull request for it, and invites design proposals. In November a maintainer wrote that it is ["not on the current plan"](https://github.com/kirodotdev/KiroCrew/issues/13892#issuecomment-6656010873).
- **A smaller shape.** In September a maintainer suggested that a person chooses the harness when the chat is created, ["locked after the first message"](https://github.com/kirodotdev/KiroCrew/pull/11863#issuecomment-5841239029).
- **A [draft proposal](https://github.com/kirodotdev/KiroCrew/blob/8a23ec85c7874ace6f8bb3cee14e70268e997c08/docs/request-for-change/rfc-chat-backend-selection.md)** lets a chat change harness but start fresh. It rejects copying the conversation "for now".
- **Who decides.** In October a maintainer's review said that sending a transcript to another provider ["is a human decision"](https://github.com/kirodotdev/KiroCrew/pull/19599#pullrequestreview-5692409208). The same review would let an agent change the harness only for chats it created itself, and leave all others to a person.
- **Usage limits.** In December a maintainer wrote that a chat staying on its harness is ["a deliberate choice of the current design"](https://github.com/kirodotdev/KiroCrew/issues/51147#issuecomment-7620433708), and that changing it needs a design sign-off. Sub-agents can already [fall back to another harness](https://github.com/kirodotdev/KiroCrew/blob/8a23ec85c7874ace6f8bb3cee14e70268e997c08/docs/request-for-change/rfc-acp-backend-failover.md) if the owner turns that on.
- **A model for each harness.** In December a maintainer tried one small model for each harness, then closed it as ["not needed now"](https://github.com/kirodotdev/KiroCrew/pull/56475#issuecomment-7904593249) because another setting already covers that use.

Much of the earlier design and code here is by billygerhard ([#19438](https://github.com/kirodotdev/KiroCrew/pull/19438), [#19599](https://github.com/kirodotdev/KiroCrew/pull/19599)). In December, two people [offered to work on a small picker for new chats](https://github.com/kirodotdev/KiroCrew/issues/13892#issuecomment-7881469891) and asked whether it would be welcome. We found no maintainer's answer yet.

## Overlap with the jj work

A [parallel design adds Jujutsu (jj) support](https://github.com/oabouelleil/KiroCrew/blob/omar/design-jj/design/README.md). Where the two overlap is being listed. The two design branches are never merged.
