# Rearward D405 mount I2

**Retired prototype.** The integral printed stud broke inside the D405 during
the physical fit test. Keep this revision as a geometry reference only.

One-piece fit prototype for the stock SO-101 follower gripper. I2 uses the
I1 wrist interface with the same 8.1 mm screw pitch, the two solid locator
pins and the original screws. The tripod seat moves 8.2 mm toward the
wrist and 4 mm outward from the wrist face in the I1 design coordinates.
The seat angle remains 35° for this prototype.

The camera spins onto an integral right-hand ¼″-20 stud with a 4.1 mm
projection and a tapered lead-in. The camera bottom seats directly on
the sloped pad. Use light hand pressure on the printed thread.

## Fit test

1. With the printed mount off the arm, thread it into the disconnected
   D405 by hand. The camera should seat flat. Stop at the first sign of
   binding.
2. Check that the two locator pins enter freely and the mount sits flush.
   Install the mount using the two stock screws before attaching the camera.
3. With USB unplugged, spin the D405 onto the stud and check clearance
   around the arm. Check that the camera seats with its lenses facing the
   jaws. Reconnect USB and check the cable during the normal supervised
   wrist envelope and rest transition.
4. In the actual pickup pose, look for both jaw tips and the object through
   the full opening and closing stroke. Target the lower 35–40% of the frame
   for the jaws.

## Files and checks

- `D405_I2_Mount_Only.3mf` is the print plate. Bambu Studio verified
  a single mount on the X2D profile with a 0.4 mm nozzle, Generic PLA,
  0.16 mm layers, and tree supports. The stud axis is vertical.
- The earlier `D405_rearward_integral_stud_I2.3mf` includes a separate
  thread coupon.
- Both STL exports passed watertight readback. The generator checks wrist
  screw axes, driver access, locating-face geometry, and a full nominal
  camera-body turn against the bracket. The turn check uses the D405 outer
  dimensions from the manufacturer drawing and omits the arm and cable.
- Actual thread fit, final camera heading, arm and cable clearance, and
  camera framing remain physical checks.
