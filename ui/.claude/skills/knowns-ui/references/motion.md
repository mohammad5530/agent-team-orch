# Motion

Read this before adding or changing any animation around Knowns UI. The installed components already follow it.

## Tokens

| Token | Value | Use |
| --- | --- | --- |
| `--kn-dur-fast` | 120 ms | hover, press, exits, things seen many times a day |
| `--kn-dur` | 180 ms | a fold opening, a row arriving, a status change |
| `--kn-dur-slow` | 280 ms | a number counting, a meter filling, the largest move in a frequent change |
| `--kn-dur-travel` | 420 ms | something crossing its container, a digit rolling |
| `--kn-dur-celebrate` | 760 ms | the whole budget of a rare confirm told in beats (Liked, Approved, Verified) |
| `--kn-ease-out` | | anything that enters, leaves, opens or closes |
| `--kn-ease-inout` | | something already on screen that moves or resizes, fill bars |

In classes: `transition-[opacity,transform] duration-(--kn-dur) ease-(--kn-ease-out)`. Always name the easing and the duration; do not rely on Tailwind's defaults. No new `cubic-bezier` values and no raw millisecond numbers.

## Rules

- Animate only with a purpose: show what changed, keep spatial continuity, or confirm a press. "It looks nice" is not one.
- The more often a person sees it, the less it moves. Menus and keyboard-driven surfaces fade (opacity, 120 ms) and do not travel.
- Animate state changes only: nothing on first render, nothing when a value did not change.
- Never use ease-in for UI; it makes the interface feel late.
- Exits use the same easing and direction as the enter, about two thirds as long.
- Move only `transform` and `opacity` (`grid-template-rows` for folds). Never animate width, height, top, left or margin.
- Frequent changes stay at 280 ms or less; travel is 420 ms; a rare celebration is 760 ms in all. Never scale a surface from 0 or below 0.9; only a small glyph (32 px or less) in a rare confirm may start at 0.3. Travel 4 to 8 px for rows and text.
- Press is quick down, springy up: 0.97 for a button, 0.94 for a chip or stepper, 0.9 for a handle while held. Hover changes colour or opacity only, except a hover scale on a handle or picker cell, and lifts on marketing pages.
- Stagger in the order of the cause (a carry from the right, a ripple from its origin), 14 to 55 ms a step, 240 ms in all at most.
- A drag is decided at release: commit by distance, or a shorter distance at speed; ignore speed after 80 ms still; carry the speed into a spring. Blur only up to 3 px on a turning digit; stretch at most 15% while moving.
- Reduced motion: transitions finish at once and the final state is correct. knowns.css does this for any class containing `kn-`, so name custom keyframes `kn-*`.
- Never delay input or a result for an animation.
