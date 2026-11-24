"""Calculate a point cloud from generated raw IQ.

File version: 0.2.1
"""

from examples.synthetic_iq import synthetic_iq
from rmc_studio.radar import RadarProfile, estimate_points, spectrum


def main():
    profile = RadarProfile("a" * 64, 3.57e6, 58e9, 4e9, 4.16e13, 40)
    bins, power = spectrum(synthetic_iq())
    points = estimate_points(bins, power, profile)
    assert len(points) == 1 and points[0]["xyz_m"] is not None
    print(f"points={len(points)} range={points[0]['range_m']:.2f} m")


if __name__ == "__main__":
    main()
