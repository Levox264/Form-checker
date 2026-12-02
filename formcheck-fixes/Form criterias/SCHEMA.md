# Form criteria format (schema version 2)

Each `.txt` file is JSON. Shared defaults are in `_engine.json`. All thresholds are starting values that need tuning on video.

## Evaluation order
1. **Visibility**: if a required landmark is below `minVisibility`, show "can't see you" and judge nothing.
2. **gates**: orientation checks, true for the whole exercise. If one fails for `gateExitMs`, drop the current rep or stop the timer.
3. **setup**: must all pass for `setupHoldMs` before the first rep or the hold.
4. **phases** (reps) or **hold**.
5. **rules**.

## Limits
`allowedMin` and `allowedMax` always describe the ACCEPTABLE range. A value outside it is a fault.

## Reps
- A rep attempt starts when `signal` drops below `attemptBelow`.
- It ends when the signal rises above `returnAbove`. Attempts shorter than `minRepMs` are ignored.
- The gap between the two thresholds is the hysteresis.

| evaluate | Judged value |
|---|---|
| frame | Every frame (setup passed), fault must last `minDurationMs` or the default |
| repMin / repMax | Lowest / highest value during the attempt |
| atBottom | Value at the frame where the signal is lowest |
| repEnd | Highest value from the return until the next attempt starts. For the last rep, close it when a gate fails, the set is stopped, or after 2 s |

A rep is counted after `repEnd` is judged. Severity `invalid` rejects the rep; `warning` only gives the cue.

## Holds
The timer starts when all `hold.conditions` pass for `enterMs`, and stops when one fails for `exitMs` (apply hysteresis). An active `invalid` rule also pauses it.

## Metrics
| kind | Meaning |
|---|---|
| angle | Angle at the middle point, 0-180, from pixel coordinates |
| tilt | Unsigned angle of the line from the reference axis, 0-90 |
| lineOffset | Perpendicular distance of a point from a line. `positive: down` = toward the floor. `positive: ventral` = toward the athlete's front (nose side of the ear) |
| offset | Signed distance from the first point to the second. `up` = against gravity. `headward` = horizontal, in the direction from hip to shoulder |
| distance | Unsigned distance |
| widthRatio | Distance between `points` divided by distance between `over` |
| min / max | Smallest / largest of other metrics |
| range | Max minus min of a metric within `windowMs` |

`relativeToSetup: true` subtracts the value measured during setup.

Always multiply normalized x by frame width and y by frame height before calculating. Keep the camera level.

## Points that are not MediaPipe landmarks
- `mid_x`: midpoint of left and right x
- `mouth`: midpoint of landmarks 9 and 10
- `toe`: foot index (31, 32)
- `bar`: midpoint of both wrists
- `floor`: height of the lowest heel or toe in a standing calibration before the set, with the camera not moved afterwards
- `torsoLength`, `armLength`, `upperArmLength`, `legLength`, `footLength`, `shoulderWidth`: measured during calibration

## Sides (`sides.mode`)
| mode | Unprefixed names mean |
|---|---|
| near | The side with the higher mean visibility, locked at setup |
| lower | The side closer to the floor (side plank) |
| mid | Midpoint of left and right |
| both | Files use `left_` / `right_`; unprefixed names use the near side or the midpoint in front view |
| working | `working_` / `extended_` resolve as described in the file |
| front_rear | `front_` / `rear_` resolve as described; `shoulder` is the near side |
| upper_lower | `upper_` / `lower_` resolve as described |

## Variants (merge rules)
- `metrics`: merged by name; each definition given replaces the old one completely
- `overrideRules`: keyed by rule id; given fields replace old ones; `null` removes a limit
- `disableRules`: rule ids to drop
- `addRules`: extra rules
- `camera`, `sides`, `landmarks`, `gates`, `setup`, `phases`, `hold`: replaced completely
- An empty variant is only a label. Grip, equipment and wall use cannot be detected from the pose; the user selects the variant.
