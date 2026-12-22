# Kombucha for Home Assistant

Tracks kombucha batches per vessel: which phase each jar is in, how long it has been there, when
it is due, and your manual pH readings.

## Installation

In HACS: ⋮ → **Custom repositories** → add `https://github.com/dominikfrey/ha-kombucha` with type
**Integration**, then download **Kombucha** and restart Home Assistant.

Or copy `custom_components/kombucha` into the `custom_components` folder of your Home Assistant
configuration and restart.

Then go to **Settings → Devices & services → Add integration → Kombucha**, once per vessel. Enter
a name, the F1 and F2 durations in days and, optionally, a temperature sensor. **Configure**
changes the durations and the sensor later; new durations also apply to the running phase.

## Phases

`idle` → `f1` → `f2` → `done`, and from `done` back to `f1` with the next batch.

F2 usually happens in bottles while the jar takes the next F1. Add the bottles as a vessel of
their own: on bottling day call `finish` and `start_f1` for the jar and `start_f2` for the bottles,
and call `finish` for the bottles when they go in the fridge.

| Action | Allowed in | Effect |
|---|---|---|
| `kombucha.start_f1` | `idle`, `done` | Starts a new batch and clears the last pH |
| `kombucha.start_f2` | `idle`, `f1`, `done` | Starts the second fermentation; outside `f1` as a new batch |
| `kombucha.finish` | `f1`, `f2` | Ends the batch, also one without F2 or one you throw away |
| `kombucha.log_ph` | always | Records a reading: `ph`, 0 to 14 |

In any other phase the action fails and changes nothing, so scanning a tag twice does not reset
the start time. Target the vessel's device or any one of its entities.

`start_f1` and `start_f2` take an optional `started_at`, and `finish` an optional `finished_at`, for
something that happened earlier than you record it. A time without an offset is local time:

```yaml
action: kombucha.start_f1
target:
  entity_id: sensor.jar_1_phase
data:
  started_at: "2026-12-21 20:00:00"
```

## Entities

Shown for a vessel named `Jar 1`. The IDs follow the language of your Home Assistant, for example
`sensor.jar_1_tage_in_phase` in German.

| Entity | Description |
|---|---|
| `sensor.jar_1_phase` | `idle`, `f1`, `f2` or `done`. The attribute `temperature_sensor` holds the linked sensor. |
| `sensor.jar_1_days_in_phase` | Full days since the phase started; unknown in `idle` and `done` |
| `sensor.jar_1_phase_due` | Start plus configured duration; unknown in `idle` and `done` |
| `sensor.jar_1_bottled` | When F2 of the current batch started |
| `sensor.jar_1_finished` | When the batch was finished; unknown again once the next one starts |
| `binary_sensor.jar_1_due` | On once the duration is reached |
| `number.jar_1_ph` | Last pH reading of the current batch |
| `text.jar_1_tea` | Kind of tea, free text |
| `number.jar_1_sugar_f1` | Sugar for F1 in grams, in the whole vessel |
| `number.jar_1_sugar_per_bottle` | Sugar for F2 in grams per bottle |
| `text.jar_1_additions` | Additions for F2, free text, for example `ginger, lemon juice` |

You fill in the pH and the recipe yourself. They are cleared when the next batch starts in a vessel
that is `done`; what you enter in an `idle` vessel is kept for the batch you start next.

The recorder deletes state history after 10 days by default (`purge_keep_days`). A batch usually
takes longer, so raise it if you want the pH curve of a whole batch.

## Events

| Event | Data |
|---|---|
| `kombucha_phase_changed` | `vessel`, `device_id`, `from_phase`, `to_phase` |
| `kombucha_due` | `vessel`, `device_id`, `phase`, `started_at`, `due_at` |

`kombucha_due` is sent once per phase. If a phase becomes due while Home Assistant is down, the
event follows right after startup.

## Examples

Notification when a phase is due:

```yaml
alias: "Kombucha: due"
triggers:
  - trigger: event
    event_type: kombucha_due
actions:
  - action: notify.mobile_app_my_phone
    data:
      title: "{{ trigger.event.data.vessel }}"
      message: "{{ trigger.event.data.phase | upper }} is due."
mode: queued
```

NFC tag on the jar that moves it to the next phase:

```yaml
alias: "Kombucha: jar 1 tag"
triggers:
  - trigger: tag
    tag_id: my-jar-1-tag
actions:
  - choose:
      - conditions:
          - condition: state
            entity_id: sensor.jar_1_phase
            state: f1
        sequence:
          - action: kombucha.start_f2
            target:
              entity_id: sensor.jar_1_phase
      - conditions:
          - condition: state
            entity_id: sensor.jar_1_phase
            state: f2
        sequence:
          - action: kombucha.finish
            target:
              entity_id: sensor.jar_1_phase
    default:
      - action: kombucha.start_f1
        target:
          entity_id: sensor.jar_1_phase
mode: single
```

Dashboard button:

```yaml
type: button
name: Start F2
icon: mdi:chart-bubble
tap_action:
  action: perform-action
  perform_action: kombucha.start_f2
  target:
    entity_id: sensor.jar_1_phase
  confirmation: true
```

## Development

```bash
uv venv --python 3.14 .venv314
uv pip install --python .venv314 -r requirements_test.txt -r requirements_lint.txt
.venv314/bin/python -m pytest
```
