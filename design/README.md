# Choosing and switching harnesses in Kiro Crew

> Working notes on a personal fork. This is not an official Kiro Crew document, and the maintainers have not agreed to anything here.

**Status on 26 December 2026:** a direction is chosen. Eight changes are built, the next ones are being built, and the rest is a plan.

A *harness* is the agent program that runs a chat, such as Kiro Agent, Claude Code or Codex. Kiro Crew can run several, but ordinary chats all follow one default. This work lets you and your agents use them side by side, by one rule: **a chat stays on its harness. When a person, an agent or a usage limit needs another one, the work goes on in a new chat that can look things up in the old one.**

## What you get, in build order

### Built

Each link opens the change's branch on this fork.

- **A limit shows its exact reset,** when the harness gives one. A spent quota is no longer retried as if the service were busy. ([`fix/quota-error-final-limit`](https://github.com/oabouelleil/KiroCrew/tree/fix/quota-error-final-limit))
- **A limit pauses only its own harness.** Background work on the others goes on. ([`fix/usage-limit-pause-per-harness`](https://github.com/oabouelleil/KiroCrew/tree/fix/usage-limit-pause-per-harness))
- **A failed start keeps the old session.** A chat whose new harness can't start can go back to where it was. ([`fix/failed-harness-start-keeps-conversation`](https://github.com/oabouelleil/KiroCrew/tree/fix/failed-harness-start-keeps-conversation))
- **Sub-agents say why they can't go on.** When their harness can't start, a follow-up or retry is refused with the reason. ([`fix/subagent-refuse-missing-harness`](https://github.com/oabouelleil/KiroCrew/tree/fix/subagent-refuse-missing-harness))
- **Settings says what doesn't run,** when the harness in use doesn't offer your default model or effort. ([`fix/settings-names-running-model`](https://github.com/oabouelleil/KiroCrew/tree/fix/settings-names-running-model))
- **Agents see how full each plan is,** in `resource_status`. So far only the Kiro account and a running Codex give numbers. ([`feat/harness-limits-tool`](https://github.com/oabouelleil/KiroCrew/tree/feat/harness-limits-tool))
- **Each harness keeps its own default model and effort.** Switch away and back, and your first pick is there again. ([`fix/default-model-per-harness`](https://github.com/oabouelleil/KiroCrew/tree/fix/default-model-per-harness))
- **An agent finds old tool output by a few words.** Given an old chat's ID, it can search what tools printed there, and read it. ([`feat/search-one-chat-tool-output`](https://github.com/oabouelleil/KiroCrew/tree/feat/search-one-chat-tool-output))

### Being built

- **Old chats stay.** When you change the default, old chats keep their harness. One button moves them to the new default, and it asks first.
- **After a busy service, a chat tries again by itself** for up to 45 minutes. It's off at first. This is step 1 of a wait that lasts. Steps 2 and 3 are planned below.
- **Conductors hear.** A conductor is an agent that hands work to other chats. It learns when a worker is at its limit or needs an OK, and can hand the work to another.
- **A count of stops,** only for this fork: how often a limit or a busy service stops work. It holds no text and stays on your computer.
- **A list of old tool calls.** When a chat starts again from its text, its agent sees which calls it had made, and can read their results.

### Planned, roughly in this order

- **A wait that lasts,** steps 2 and 3:
  - **Step 2:** at a limit, what arrives by itself is held, such as loops and job results. After the reset, waiting chats start one after another.
  - **Step 3:** the wait survives a restart, and a switch, off at first, lets chats go on by themselves after a limit. This step is built only if the count shows that limits really stop work.
- **An agent looks up its own chat's past** without asking you to click each time.
- **Continue in a new chat,** on the same harness. The new chat gets the latest messages and can search the old one, which stays as it was.
- **A harness for each new chat.** You pick it when you open the chat. One list, empty at first, says where your agents may send work.
- **Continue with another harness.** You see first what goes to the other provider, and the button names it: "Send to Codex". Private chats, Bots, app chats and chats that others wrote in are left out.

## What it doesn't do, and why

- **Agents don't carry a chat to another harness by themselves.** They can start new work with a short brief on harnesses you've listed, and ask you for the rest. Nothing shows yet that more is needed, and a maintainer's review said that sending a transcript to another provider ["is a human decision"](https://github.com/kirodotdev/KiroCrew/pull/19599#pullrequestreview-5692409208). The same review would let an agent change the harness only for chats it created itself.
- **A chat itself doesn't change harness,** except with the button for old chats. Bots keep their own setting, as today. A move copies only the newest messages, [without tool results](https://github.com/kirodotdev/KiroCrew/blob/8a23ec85c7874ace6f8bb3cee14e70268e997c08/src/kiro_crew/context_assembly/replay.py#L23-L35). A new chat that can search the old one keeps more.
- **No time for "when it runs out".** Our forecasts from earlier readings were wrong too often. A later step may say "should last" or "may not last".
- **Not every reset is known.** Kiro Agent gives it, and so does Codex while it runs. Claude Code gives it only once a chat has stopped at the limit. The others don't.
- **Those others can't take over a chat at first.** A test must show that they can search an old one. They get the other pieces.
- **Some work stays on the default harness:** titles, memory notes, suggestions, workflow steps and jobs that start fresh. Kiro Workflows need Kiro Agent as the default.

## How it fits upstream

- **Nothing is asked yet.** Large changes start with an issue or a request for change, as the [contributing guide](https://github.com/kirodotdev/KiroCrew/blob/fe284dd1f801033f966dd51eb715063b133e3949/CONTRIBUTING.md#L302-L318) asks. Until the maintainers agree, they stay on this fork.
- **It builds on** the "Continue automatically" button at a limit, the [harness choice for sub-agents](https://github.com/kirodotdev/KiroCrew/pull/18150), and the [preview of that choice for full sessions](https://github.com/kirodotdev/KiroCrew/pull/33659).
- **Step 1 of the wait sits beside an accepted plan,** the [provider throttle queue](https://github.com/kirodotdev/KiroCrew/blob/fe284dd1f801033f966dd51eb715063b133e3949/docs/request-for-change/rfc-provider-throttle-queue.md). There, a throttled chat waits in a queue. It's off at first and not built yet. Our step begins where that queue gives up, and also covers server errors and lost connections. [#59202](https://github.com/kirodotdev/KiroCrew/issues/59202) asks for it.
- **Step 2 of the wait comes after** [#58090](https://github.com/kirodotdev/KiroCrew/pull/58090), which is open with changes requested. That repairs [#58007](https://github.com/kirodotdev/KiroCrew/issues/58007), where an automatic nudge ends a chat's wait for its reset.
- **"Conductors hear" needs a yes first.** Upstream decided that [a worker's own report is what wakes its conductor](https://github.com/kirodotdev/KiroCrew/blob/fe284dd1f801033f966dd51eb715063b133e3949/docs/request-for-change/rfc-wake-on-stop-signal.md). There are few exceptions, such as a report that got lost. We'd ask for one more: a worker that can't report, because it's at its limit or waits for an OK.
- **Open requests:** [a harness for each chat, #13892](https://github.com/kirodotdev/KiroCrew/issues/13892), and [a new chat with a hand-over summary, #45661](https://github.com/kirodotdev/KiroCrew/issues/45661). Both are parked. For the first, the project [designs such features itself](https://github.com/kirodotdev/KiroCrew/issues/13892#issuecomment-6053869180) and takes proposals.
- **It keeps today's rule.** A maintainer called staying on one harness ["a deliberate choice of the current design"](https://github.com/kirodotdev/KiroCrew/issues/51147#issuecomment-7620433708).
- **Earlier work** is by billygerhard: a [merged draft proposal, #19438](https://github.com/kirodotdev/KiroCrew/pull/19438), and a [closed pull request, #19599](https://github.com/kirodotdev/KiroCrew/pull/19599).
- **Older branches here,** `feat/switch-chat-harness`, `feat/session-set-backend` and `feat/auto-switch-harness-on-limit`, were earlier tries. They aren't part of this plan.

## What isn't known, and what would change the plan

- **Long, real chats.** We tested six invented jobs, with chats of up to 75,000 tokens and the same model on both sides. A brief alone kept 84% of what mattered. With a line that says where the old chat is, and a search, it was 99 to 100%. If longer chats or another model do worse, "Continue with another harness" waits.
- **How often work stops with nobody there.** If limits rarely stop it, the saved wait isn't built. If they often do while a listed harness has room, we look again at agents carrying work over.
- **What people press.** If most would rather wait than go on in a new chat, the last pieces matter less.
- **What upstream decides.** If it builds its own harness choice for each chat, that replaces the one here.

**Beside this:** a [parallel design adds Jujutsu (jj) support](https://github.com/oabouelleil/KiroCrew/blob/omar/design-jj/design/README.md). The two design branches are never merged.
