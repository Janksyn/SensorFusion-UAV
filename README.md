# SensorFusion-UAV

Experimental real-time radar and stereo vision sensor
fusion for unmanned aerial vehicles.

## Project status

Computationally validated on Raspberry Pi.
Physical calibration and flight validation remain pending.

## Architecture

Stereo and radar UDP reception, temporal buffering,
observation conversion, preliminary spatial transformation,
sensor fusion, collision risk assessment and offline
MAVLink serialization.

## Features

- Asynchronous radar and stereo reception.
- Temporal buffering and observation expiration.
- 144 internal angular sectors at 2.5 degrees.
- Conservative minimum-distance representation.
- Experimental collision risk assessment.
- MAVLink 2 OBSTACLE_DISTANCE serialization.
- 72 output sectors at 5 degrees.
- Real-time fusion at 15 Hz.

The angular map does not imply complete physical coverage
or calibrated angular accuracy.

## Repository structure

| Directory | Purpose |
|---|---|
| fusion | Sensor fusion algorithms |
| interfaces | UDP reception and MAVLink encoding |
| calibration | Calibration and experimental analysis |
| tests | Functional tests and benchmarks |
| data/processed | Selected validation summaries |

## Dependencies

Validated with Python 3.13.5 and pymavlink 2.4.50.

Install dependencies in a Python virtual environment:

    python -m pip install -r requirements.txt

## Computational validation

| Metric | V1 | V2 |
|---|---:|---:|
| Mean processing time | 9.861 ms | 4.873 ms |
| P99 processing time | 14.558 ms | 9.323 ms |
| Throughput | 101.41 Hz | 205.23 Hz |

Mean processing time reduction: 50.59%.

Equivalent results were obtained across 1480 recorded
sensor events.

## Real-time validation

| Metric | Result |
|---|---:|
| Duration | 60.006 s |
| Stereo messages | 900 |
| Radar messages | 3533 |
| Accepted messages | 4433 |
| Rejected messages | 0 |
| Observed sequence gaps | 0 |
| Out-of-order messages | 0 |
| Fusion snapshots | 901 |
| Fusion frequency | 15.015 Hz |
| Missed deadlines | 0 |
| Mean snapshot processing | 5.551 ms |
| Maximum snapshot processing | 18.058 ms |
| CPU, single-core equivalent | 20.56% |
| CPU, four-core normalized | 5.14% |

## Functional validation

- Spatial transformation: 10 tests passed.
- Obstacle fusion: 15 tests passed.
- MAVLink encoding: 5 checks passed.

The test scripts protect existing result files against
overwriting. Use a separate working copy for repeated tests.

Dataset-dependent tests require the original experimental
datasets, which are not distributed with this repository.

## Running the live receiver

External sensor acquisition processes must publish
compatible JSON messages to UDP ports 51001 and 51002.

    python interfaces/integrated_receiver_v2.py --duration 60 --rate 15

## Current limitations

- Physical spatial calibration is preliminary.
- Physical acquisition synchronization is unverified.
- Spatial association remains experimental.
- Risk assessment parameters are experimental.
- Vertical collision assessment is incomplete.
- Operational MAVLink transmission is disabled.
- ArduPilot integration requires further validation.
- External sensor acquisition software is required.
- Raw experimental datasets are not included.

Not validated for autonomous collision avoidance.

## References and acknowledgments

- MAVLink: https://mavlink.io/
- pymavlink: https://github.com/ArduPilot/pymavlink
- ArduPilot: https://ardupilot.org/
- Radar acquisition:
  https://github.com/Janksyn/dji-agras-radar
- Stereo vision:
  https://github.com/Janksyn/StereoVision-UAV-Independent

External projects retain their respective authorship
and licensing terms.

## Author

Janksyn Bertozzi

<!-- BEGIN PUBLICATION REFERENCES -->

## External projects and attribution

### DJI Agras radar acquisition

Original project by leommxj:

- https://github.com/leommxj/dji-agras-radar

Experimental fork:

- https://github.com/Janksyn/dji-agras-radar

Radar acquisition is performed by a separate process
communicating with the fusion system through UDP.

No permission to relicense third-party radar software
is implied by this repository.

### Stereo vision acquisition

Independent stereo vision project:

- https://github.com/Janksyn/StereoVision-UAV-Independent

Stereo acquisition is performed by a separate process
communicating through UDP.

### Communication and flight control

- Python: https://www.python.org/
- MAVLink: https://mavlink.io/
- pymavlink: https://github.com/ArduPilot/pymavlink
- ArduPilot: https://github.com/ArduPilot/ardupilot

The installed pymavlink 2.4.50 package declares LGPLv3
in its package metadata.

External projects retain their respective copyright
and licensing terms.

## Reproducibility

The repository includes selected experimental validation
summaries. Raw sensor datasets are not distributed.

Dataset-dependent tests require the original recordings.

Some tests and live acquisition scripts create output
files using exclusive creation mode. Existing results
must be moved out of a disposable working copy before
repeating those tests.

## License

Original SensorFusion-UAV code is licensed under the
MIT License. See LICENSE.

This license does not override third-party rights or
the licensing terms of external software.

<!-- END PUBLICATION REFERENCES -->
