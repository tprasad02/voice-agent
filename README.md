# voice-agent

![Python 3.12](https://img.shields.io/badge/python-3.12-blue)

An AI voice assistant that answers repair calls for **Harbor Homes**, a (fictional)
apartment management company. It works out what is wrong and how urgent it is, finds
the tenant, offers real openings from the technicians' calendar, and alerts the
on-call person in an emergency. You can talk to it from your browser with a single
API key.

> A pipe that bursts at 2am doesn't wait for the office to open. If nobody picks up,
> the tenant is stuck and the damage gets worse. If everything goes to the on-call
> person, they get woken up for dripping taps. The useful part is **telling those two
> calls apart and acting on each one**.

This is a portfolio project. The company, tenants, technicians, addresses and phone
numbers are invented, and the calendar is a local database **by design**: the agent
takes real actions with real consequences, such as a slot being gone once it is
booked, without touching anyone's actual calendar.

**Status:** triage, tenant lookup, open times, booking and on-call alerts work in the
browser. See [Evals](#evals) for the problems found so far.

![A test call: water is coming through the ceiling, and the alert appears with the caller's name and address](docs/demo.jpg)

## Quickstart (browser, one key)

You need Python 3.12 and a [Deepgram](https://console.deepgram.com/signup) API key.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env            # then put your DEEPGRAM_API_KEY in .env
.venv/bin/python web.py         # then open http://localhost:8000
```

Click **Start talking** and allow the microphone. Headphones help if the agent
interrupts itself.

To be recognised as a tenant, give one of the sample numbers in
[`database.py`](database.py), such as 555 010 0101 for Maya Torres.

| Command | What it does |
| --- | --- |
| `.venv/bin/python web.py` | Talk to the agent in your browser |
| `.venv/bin/python database.py` | Reset the calendar to fresh sample data |
| `.venv/bin/python -m unittest` | Test the actions (16 tests, offline) |

## Configuration

| Setting | Where | Default |
| --- | --- | --- |
| `DEEPGRAM_API_KEY` | `.env` | None, required |
| Speech-to-text model | `config.json`, `agent.listen` | `nova-3` |
| Language model and temperature | `config.json`, `agent.think.provider` | `gpt-4o-mini`, 0.3 |
| Prompt | `config.json`, `agent.think.prompt` | Harbor Homes; `{now}` becomes the current date and time on each call |
| Tool descriptions | `config.json`, `agent.think.functions` | The four tools below |
| Voice | `config.json`, `agent.speak` | `aura-2-thalia-en` |
| Greeting | `config.json`, `agent.greeting` | Introduces itself as an AI assistant |
| Web page port | `PORT` in `web.py` | 8000 |
| Phone server port | `PORT` in `main.py` | 5001 |
| Visit times, days ahead, sample data | Top of `database.py` | Weekdays at 8, 10, 1 and 3, two weeks ahead |

Deepgram connects to the language model itself, so no separate key is needed for it.

## Tech stack

| Layer | Choice |
| --- | --- |
| Language | Python 3.12, `asyncio` |
| Speech-to-text, turn-taking, text-to-speech | [Deepgram Voice Agent API](https://developers.deepgram.com/docs/voice-agent) (Nova-3 and Aura-2) |
| Language model | OpenAI `gpt-4o-mini`, through Deepgram |
| Live audio | WebSockets, with the `websockets` library |
| Calendar, tenants and alerts | SQLite |
| Web page | Plain HTML and JavaScript with the Web Audio API |
| Tests | `unittest` |

## Architecture

```mermaid
flowchart LR
    Caller([Caller]) <-->|voice| Page[Browser page<br/>mic and speaker]
    Page <-->|8 kHz mu-law audio<br/>over WebSocket| Server
    subgraph Server["Python server"]
        Bridge[Audio bridge<br/>main.py]
        Tools[Tools<br/>repair_functions.py]
    end
    Bridge <-->|audio and events<br/>over WebSocket| DG
    subgraph DG["Deepgram Voice Agent API"]
        STT[STT<br/>Nova-3] --> LLM[LLM<br/>gpt-4o-mini]
        LLM --> TTS[TTS<br/>Aura-2]
    end
    Bridge -->|tool calls| Tools
    Tools --> DB[(SQLite<br/>calendar, tenants, alerts)]
    DB -->|live view| Page
```

Three tasks run at once for each call: one receives the caller's audio, one sends it
to Deepgram, and one handles what comes back. What comes back is either audio to play
or an event, such as a request to run a tool.

**Interruptions.** When the caller starts talking, Deepgram sends
`UserStartedSpeaking`. The server passes on a `clear` message and the page drops any
speech it hasn't played yet.

**Browser or phone.** The page sends the same messages as a Twilio phone call, so
`main.py` serves both. [`twiml.xml`](twiml.xml) holds the Twilio instructions, but the
phone route has not been tested on a real call.

| File | Purpose |
| --- | --- |
| [`main.py`](main.py) | Connects the caller's audio to Deepgram and runs tools |
| [`repair_functions.py`](repair_functions.py) | The actions the agent can take |
| [`database.py`](database.py) | Tables, sample data and the calendar view |
| [`config.json`](config.json) | Models, prompt, tool descriptions and greeting |
| [`web.py`](web.py), [`index.html`](index.html) | The browser page and its server |

## Tools

The agent can only affect the world through these functions.

| Tool | Purpose | Status |
| --- | --- | --- |
| `find_tenant(phone)` | Look up who is calling, from the groups of digits they said. | Working |
| `check_open_times(trade, day)` | Find up to three open visits and return a slot ID for each. | Working |
| `alert_on_call(problem, tenant_id, alert_id)` | Alert the on-call person, or add the caller's details to an earlier alert. | Working |
| `book_repair(tenant_id, slot_id, problem, urgency)` | Book an open slot. | Working |

An alert is a row in the database shown on the page. It does not message anyone.

## Conversation correctness

**Enforced by code**, whatever the model says:

- **No double bookings.** The database allows only one active booking per slot.
- **Taken slots are never offered.** Open times leave out anything already booked.
- **No booking a slot that doesn't exist.** The database rejects unknown slot IDs.
- **Incomplete alerts are flagged.** If the caller is unknown, the tool result says so.

**Requested in the prompt**, so the model can still get these wrong:

- **Danger first.** Gas, fire, smoke or a person in danger means leave and call 911.
- **Urgency.** Immediate emergencies alert the on-call person before anything else.
- **Honest outcomes.** Never claim something was booked or alerted unless the tool
  succeeded, and never promise when help will arrive.
- **Confirmation.** Repeat the problem and time, and get a clear yes before booking.

## Evals

**Not built yet.** So far there are offline tests for the tools and scripted
calls using a synthetic voice:

| Call | Result |
| --- | --- |
| Small leak under the sink | Correct urgency, tenant and time. Said plainly that it could not book. |
| Ceiling coming down, first version | Alerted at once, but never added the caller's address. Led to `alert_id`. |
| Ceiling coming down, after the fix | Alert had the name and address, but it was sent only after the caller gave a phone number, although the agent had said it would do it right away. |
| Booking, phone number said with pauses | Failed. Looked up each group of digits as a separate number, so nothing was booked. Now fixed, see below. |
| Booking, phone number said in one go | Booked the time the caller chose. |
| Booking, slot taken by someone else at the last moment | Said the time was taken and offered the next one. |

The third result is an open problem: if that caller had hung up early, nobody would
have been told.

**Fixing the phone number.** The first fix rejected incomplete numbers and told the model
to join the pieces. In one of four calls it joined them wrongly (5550101010). Now the model
passes the groups of digits as it heard them and the code joins them. The number was then
right in all 12 calls, 9 of them with pauses. One of those calls still failed to book,
because the model sent the wrong `tenant_id` and the error didn't say so. With a clearer
error, the last 6 calls all ended in a booking, including one where that mistake was forced.

Planned: run each scenario several times and check which tools were called, then
measure triage against New York City's public
[housing complaint data](https://data.cityofnewyork.us/resource/ygpa-z7cr.json?$limit=5),
where each problem is labelled non-emergency, emergency or immediate emergency.

## Latency

### Measured

Deepgram reports a `total_latency` for each reply. Across the 8 replies in the first
three scripted calls:

| Fastest | Median | Slowest |
| --- | --- | --- |
| 1.0 s | 2.0 s | 3.1 s |

This is a small sample on one computer, and it leaves out the browser's own audio
delay. One known cost is that the server collects 0.4 seconds of audio before sending
it on (`BUFFER_SIZE` in `main.py`), which has not been tuned yet.

## Development

```bash
.venv/bin/python -m unittest    # all tests
```

Tests use a temporary database, so they never change your calendar.
