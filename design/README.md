# Choosing and switching harnesses in Kiro Crew

> Working notes on a personal fork. This is not an official Kiro Crew document, and the maintainers have not agreed to anything here.

**Status on 26 December 2026:** fourteen changes are built, tested and on this fork. The rest is designed, not built. Nothing is proposed upstream yet.

**Six changes had no run in a pod,** a throwaway Kiro Crew built from the branch, because this work is being wrapped up. They are the last six in the table. The last two ran in automatic tests only. The change for old chats ran in a browser with stand-ins for the agents, not with a real model. The tries after a busy service haven't run live since their last repairs.

A *harness* is the agent program that runs a chat, such as Kiro Agent, Claude Code or Codex. Kiro Crew can run several, but ordinary chats all follow one default. This work lets you and your agents use them side by side, by one rule: **a chat stays on its harness. When a person, an agent or a usage limit needs another one, the work goes on in a new chat that can look things up in the old one.**

## What was found

- **A new chat keeps nearly everything if it can search the old one.** We tested six invented jobs, with chats of up to 75,000 tokens and the same model on both sides.

  | What the new agent gets | How much it kept of what mattered |
  |---|---|
  | The newest messages, [without tool results](https://github.com/kirodotdev/KiroCrew/blob/8a23ec85c7874ace6f8bb3cee14e70268e997c08/src/kiro_crew/context_assembly/replay.py#L23-L35), as when a chat moves today | 73% |
  | A written brief | 84% |
  | A brief or hand-over note that says where the old chat is, and a search | 99 to 100% |

- **Few harnesses say when a limit resets.** Kiro Agent does, and so does Codex while it runs. Claude Code says it only once a chat has stopped at the limit. The others don't.
- **We can't forecast when a plan runs out.** Estimates from earlier readings were wrong too often.
- **Some faults stood in the way.** The next table names them, each with the branch that changes it.

## What is on this fork

| On main today | With the change | Branch |
|---|---|---|
| A spent quota is retried as if the service were busy, or loses its reset time | It's final at once, and the card shows the exact reset when the harness gives one | [`fix/quota-error-final-limit`](https://github.com/oabouelleil/KiroCrew/tree/fix/quota-error-final-limit) |
| A limit on one harness pauses background work on all of them | Only its own harness waits | [`fix/usage-limit-pause-per-harness`](https://github.com/oabouelleil/KiroCrew/tree/fix/usage-limit-pause-per-harness) |
| A chat loses its old session when its new harness can't start | Once it goes back, it continues in its old session | [`fix/failed-harness-start-keeps-conversation`](https://github.com/oabouelleil/KiroCrew/tree/fix/failed-harness-start-keeps-conversation) |
| A follow-up or retry of a sub-agent is accepted although its harness can't start | It's refused at once, with the reason | [`fix/subagent-refuse-missing-harness`](https://github.com/oabouelleil/KiroCrew/tree/fix/subagent-refuse-missing-harness) |
| Settings names a default model or effort that the harness in use doesn't offer | It says so, and what to do | [`fix/settings-names-running-model`](https://github.com/oabouelleil/KiroCrew/tree/fix/settings-names-running-model) |
| A default model picked on one harness erases the one picked on another | Each harness keeps its own default model and effort | [`fix/default-model-per-harness`](https://github.com/oabouelleil/KiroCrew/tree/fix/default-model-per-harness) |
| A new chat can't find what a tool printed in an old one | Given the old chat's ID, it finds it by a few words | [`feat/search-one-chat-tool-output`](https://github.com/oabouelleil/KiroCrew/tree/feat/search-one-chat-tool-output) |
| An agent can hand work to a harness whose plan is used up | `resource_status` says how full each plan is. So far only the Kiro account and a running Codex give numbers | [`feat/harness-limits-tool`](https://github.com/oabouelleil/KiroCrew/tree/feat/harness-limits-tool) |
| A chat that starts again from its text isn't told which tool calls it had made | It gets a list of them, and can read their results | [`feat/list-old-tool-calls-in-replay`](https://github.com/oabouelleil/KiroCrew/tree/feat/list-old-tool-calls-in-replay) |
| Nobody knows how often a limit or a busy service really stops work | A local log notes each stop and how it ended, without text or names. Only for this fork | [`feat/limit-stop-counter`](https://github.com/oabouelleil/KiroCrew/tree/feat/limit-stop-counter) |
| When you change the default harness, every old chat starts a new session there with its next message | An old chat goes on in its old session. It moves only when its owner presses a button in it | [`feat/old-chats-stay-on-harness`](https://github.com/oabouelleil/KiroCrew/tree/feat/old-chats-stay-on-harness) |
| After a busy service, a chat ends on an error card and waits for you | It tries again by itself about 5, 15 and 40 minutes later, and stops after 45. It's off at first | [`feat/retry-after-busy-service`](https://github.com/oabouelleil/KiroCrew/tree/feat/retry-after-busy-service) |
| In the Normal approval mode, many agents ask you each time they look up their own chat's past | That one look-up doesn't ask. Any other chat asks as today, and Codex chats still ask for their own | [`feat/own-past-without-a-card`](https://github.com/oabouelleil/KiroCrew/tree/feat/own-past-without-a-card) |
| A conductor, an agent that gives work to other chats, hears after 15 minutes that a worker went quiet, but not why. It can't give that piece of work to another chat | It hears within minutes that the worker is at its limit or waits for an approval, and it can move the work | [`feat/conductor-hears-stuck-worker`](https://github.com/oabouelleil/KiroCrew/tree/feat/conductor-hears-stuck-worker), [`feat/hand-on-work-item`](https://github.com/oabouelleil/KiroCrew/tree/feat/hand-on-work-item) |

**Not tested yet:** a limit on a real plan, Windows and macOS. Where a run needed a limit, the provider was invented.

## Designed, not built

- **At a limit, new work waits.** What arrives by itself, such as loops and job results, is held. After the reset one chat goes first, then the others follow.
- **The wait survives a restart,** with a switch, off at first, that lets chats go on by themselves after a limit. Only if the log shows that limits really stop work.
- **Continue in a new chat,** on the same harness. The new chat gets the latest messages and can search the old one, which stays as it was.
- **A harness for each new chat.** You pick it when you open the chat. One list, empty at first, says where your agents may send work.
- **Continue with another harness.** You see first what goes to the other provider, and the button names it: "Send to Codex". Private chats, Bots, app chats and chats that others wrote in are left out.
- **Smaller parts:** one press that moves all old chats, and a sub-agent that stays on the harness it really ran on.

## What it doesn't do, and why

- **Agents don't carry a chat to another harness by themselves.** They can start new work there with a short brief, on harnesses you've listed, and ask you for the rest. A maintainer's review said that sending a transcript to another provider ["is a human decision"](https://github.com/kirodotdev/KiroCrew/pull/19599#pullrequestreview-5692409208). The same review would let an agent change the harness only for chats it created itself.
- **A chat itself doesn't change harness,** except with the button for old chats. A maintainer called staying on one ["a deliberate choice of the current design"](https://github.com/kirodotdev/KiroCrew/issues/51147#issuecomment-7620433708).
- **Eight of the eleven harnesses can't take over a chat at first.** A test must show that they can search an old one.
- **Some work stays on the default harness:** titles, memory notes, suggestions, workflow steps and jobs that start fresh. Kiro Workflows need Kiro Agent as the default.

## How it fits upstream

- **Nothing is proposed yet.** Fixes start with a bug report, and larger changes with an issue or a request for change, as the [contributing guide](https://github.com/kirodotdev/KiroCrew/blob/fe284dd1f801033f966dd51eb715063b133e3949/CONTRIBUTING.md#L302-L318) asks.
- **It builds on** the "Continue automatically" button at a limit, the [harness choice for sub-agents](https://github.com/kirodotdev/KiroCrew/pull/18150), and the [preview of that choice for full sessions](https://github.com/kirodotdev/KiroCrew/pull/33659).
- **The tries after a busy service** begin where the accepted [provider throttle queue](https://github.com/kirodotdev/KiroCrew/blob/fe284dd1f801033f966dd51eb715063b133e3949/docs/request-for-change/rfc-provider-throttle-queue.md) gives up. That queue isn't built yet. The tries also cover server errors and lost connections. [#59202](https://github.com/kirodotdev/KiroCrew/issues/59202) asks for them.
- **Work that waits at a limit** comes after [#58090](https://github.com/kirodotdev/KiroCrew/pull/58090), which is open with changes requested. It repairs [#58007](https://github.com/kirodotdev/KiroCrew/issues/58007), where an automatic nudge ends a chat's wait for its reset.
- **Some changes need a yes first,** these three above all.
  - Changing the default is today's only way to move all chats at once. With old chats staying where they are, that way goes.
  - Upstream decided that [a worker's own report is what wakes its conductor](https://github.com/kirodotdev/KiroCrew/blob/fe284dd1f801033f966dd51eb715063b133e3949/docs/request-for-change/rfc-wake-on-stop-signal.md), with few exceptions. We'd ask for one more: a worker that can't report.
  - An agent that reads its own chat's past changes what runs without an approval.
- **Two open requests ask for later parts:** [a harness for each chat, #13892](https://github.com/kirodotdev/KiroCrew/issues/13892), and [a new chat with a hand-over summary, #45661](https://github.com/kirodotdev/KiroCrew/issues/45661). Both are parked. For the first, the project [designs such features itself](https://github.com/kirodotdev/KiroCrew/issues/13892#issuecomment-6053869180) and takes proposals.
- **Earlier work** is by billygerhard: a [merged draft proposal, #19438](https://github.com/kirodotdev/KiroCrew/pull/19438), and a [closed pull request, #19599](https://github.com/kirodotdev/KiroCrew/pull/19599). The older branches here, `feat/switch-chat-harness`, `feat/session-set-backend` and `feat/auto-switch-harness-on-limit`, aren't part of this plan.

## What would change the plan

- **Long, real chats do worse** than our six invented jobs. Then "Continue with another harness" waits.
- **Limits rarely stop work.** Then the wait that survives a restart isn't built.
- **Most people would rather wait** than go on in a new chat. Then the last parts matter less.
- **Upstream builds its own harness choice for each chat.** Then that replaces ours.

**Beside this:** a [parallel design adds Jujutsu (jj) support](https://github.com/oabouelleil/KiroCrew/blob/omar/design-jj-rfc/design/README.md). The two design branches are never merged.
