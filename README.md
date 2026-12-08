<picture><source media="(prefers-color-scheme: dark)" srcset="https://nextwork.ai/static/nextwork-logo-paper.svg" /><img src="https://nextwork.ai/static/nextwork-logo-leather.svg" alt="NextWork" width="300" /></picture>

# Build a Vehicle Telemetry Decoder

**Project Link:** [View Project](https://nextwork.ai/projects/17aca6a8-803e-43bb-9e3f-b1ca0b779f29)

**Author:** Billy G

---

![](https://nextwork.ai/overjoyed_lavender_radiant_stingray/uploads/17aca6a8-803e-43bb-9e3f-b1ca0b779f29_x5o91b0d)

## Defining a Standards-Safe Telemetry Decoder

### Project purpose and standards boundary

I'm building a Python tool that turns raw hex codes into readable vehicle numbers like speed and tank level, while keeping the decoding rules in separate JSON files so I don't have to rewrite code every time a layout changes or keep fictional teaching data mixed up with real vehicle specs.

## Preparing the Python Development Environment

### Setting up Python and IDLE

In this step, I'm setting up Python 3.15.2, certificates, and a telemetry\_decoder folder with decoder.py so that I have a clean, known workspace ready before writing any decoding logic.

### Certificate installation confirmation

The two messages confirming that the certificate setup finished are:

\-- creating symlink to certifi certificate bundle

\-- update complete

![Preparing the Python Development Environment](https://nextwork.ai/overjoyed_lavender_radiant_stingray/uploads/17aca6a8-803e-43bb-9e3f-b1ca0b779f29_yu5sfo7p)

## Building a First Hexadecimal Frame Decoder

### Creating a working two-byte decoder

In this step, I'm building a simple first version of the decoder in decoder.py that reads a two-byte hex string like 2D96 and converts its byte positions into speed and tank readings, so that I can see how hard-coded byte positions work before testing what breaks when the byte order changes.

![Building a First Hexadecimal Frame Decoder](https://nextwork.ai/overjoyed_lavender_radiant_stingray/uploads/17aca6a8-803e-43bb-9e3f-b1ca0b779f29_k2bvytn0)

## Exposing the Limits of Hard-Coded Layouts

### Testing an alternate byte layout

In this step, I'm testing the unchanged decoder with the reversed hex frame 962D and saving the intended layout in alternate\_profile.json, so that I can see how hard-coded byte positions break when the byte order changes.

![Exposing the Limits of Hard-Coded Layouts](https://nextwork.ai/overjoyed_lavender_radiant_stingray/uploads/17aca6a8-803e-43bb-9e3f-b1ca0b779f29_bhwpyhwv)

### Identifying embedded byte positions

The mismatch comes from raw\_speed = payload\[0\] and raw\_tank = payload\[1\] in decode\_frame(), because those hard-coded indexes always read byte 0 as speed and byte 1 as tank level, whereas 962D stores tank level at index 0 and speed at index 1

## Creating a Profile-Driven Decoder

### Moving decoding rules into JSON profiles

In this step, I'm moving the byte positions, scaling rules, and units into separate JSON profile files (demo\_profile.json, alternate\_profile.json, and licensed\_profile.template.json) and updating decoder.py with a validated profile loader, so that one reusable decoder can read different layouts without hard-coding byte indexes or mixing fictional data with licensed definitions.

![Creating a Profile-Driven Decoder](https://nextwork.ai/overjoyed_lavender_radiant_stingray/uploads/17aca6a8-803e-43bb-9e3f-b1ca0b779f29_jl9e55qz)

### Fixing reversed-byte decoding with configuration

I moved the byte indexes, scaling rules, and units into separate JSON profile files (demo\_profile.json and alternate\_profile.json) and updated decode\_frame() to read signal\["byte\_index"\] instead of hard-coding payload\[0\] and payload\[1\], so the same decoder could follow whatever byte layout the chosen profile specifies and decode 962D into the intended speed and tank readings.

## Verifying Decoder Reliability with Automated Tests

### Adding an automated test suite

In this step, I'm adding automated unit tests in test\_decoder.py using Python's unittest framework, so that I can automatically verify both frame layouts and make sure invalid inputs or wrong frame lengths are rejected cleanly.

![Verifying Decoder Reliability with Automated Tests](https://nextwork.ai/overjoyed_lavender_radiant_stingray/uploads/17aca6a8-803e-43bb-9e3f-b1ca0b779f29_nnrnsdko)

### Protecting against malformed frames

I learned the exception tests protect against malformed hex strings like "ZZ" that aren't valid hexadecimal byte pairs (ValueError from bytes.fromhex) and frames with the wrong byte length like "2D" that don't match the profile's expected byte count, stopping bad input before it produces misleading readings or crashes.

## Extending Telemetry Through Configuration Alone

### Adding temperature decoding without changing Python

I created extended\_profile.json with frame\_bytes set to 3 and added a demo\_temperature signal at byte\_index 2 with scale 1, offset -40, and unit "°C", so the existing load\_profile() and decode\_frame() functions in decoder.py decoded raw byte 0x64 (100) into 60 °C without any changes to the Python decoder logic.

## Reflecting on Python, Profiles, and Testing

### Tools and concepts learned

The key tools I used include... Key concepts I learnt include...The key tools I used include Python (bytes.fromhex, json, pathlib, and unittest), JSON profile files, Git/GitHub, and Kiro for editing and running code. Key concepts I learnt include separating byte indexes, scales, offsets, and units into profiles rather than hard-coding them, validating profile structure before decoding, and protecting layouts and error handling with automated tests.

### Project timeline and challenge

This project took me approximately an hour across building the decoder, JSON layout profiles, unit tests, and the extended temperature profile. The most challenging part was keeping profile byte positions, scales, and offsets cleanly separated from decoder logic while fixing indentation and helper-function mismatches in my test and verification runs.

### Next learning goals

I did this project today to learn how to turn hexadecimal telemetry frames into readable readings in Python while keeping layout metadata and scaling rules inside reusable JSON profiles and verifying behavior with unittest. Another skill I want to learn is designing richer schema validation and multi-frame telemetry pipelines (like CAN/DBC-style signal definitions and automated CI checks on GitHub).
