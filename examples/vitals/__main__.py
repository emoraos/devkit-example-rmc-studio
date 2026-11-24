"""Calculate local phase and decode one example rate result.

File version: 0.2.1
"""

from examples.synthetic_iq import synthetic_iq
from rmc_studio.radar import PhaseTrace, parse_metrics, spectrum


def main():
    phase = PhaseTrace()
    phase.update(*spectrum(synthetic_iq()), timestamp_us=0, frame_hz=40)
    elapsed, radians = phase.update(
        *spectrum(synthetic_iq(0.25)), timestamp_us=25_000, frame_hz=40
    )
    rates = parse_metrics({"metrics": {
        "heart_rate": {"valid": True, "value": 72},
        "respiratory_rate": {"valid": True, "value": 15},
    }})
    print(f"local phase={radians:.2f} rad at {elapsed:.3f} s")
    print(f"example rates={rates['heart_rate']['value']:.0f} bpm, "
          f"{rates['respiratory_rate']['value']:.0f} breaths/min")


if __name__ == "__main__":
    main()
