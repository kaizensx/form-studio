MECHANISMS (form.craft.mechanisms, form.craft.fits, form.parts)
Each returns a Mech: .shapes {name: solid}, .dims (value, unit, provenance, source), .checks, .axis/.origin for joints.
  mech["name"] is a dimension's value or, for a name in .shapes, that solid (planetary()["ring"], hinge["leaf_a"]).
  craft.clearance(kind, process="fdm", material=None)   per side, mm, with its source: kind pin, knuckle, axial,
       assembled_pin, slide, snap or lip; process fdm, sla, sls (mjf), cnc, injection; PETG/TPU/PA/ABS add on FDM.
       FDM PLA: pin 0.4, slide 0.2, snap and lip 0.2. Every helper below takes its default from it; give a measured
       value (a fit coupon) instead when there is one.
  craft.pin_hinge(length, outer_d, pin_d, knuckles, clearance=None, process, material, root_r)   print-in-place;
       clearance and gap from craft.clearance, root fillets where the leaves meet the knuckles. leaf_a carries the pin. Lying flat,
       axis along X at z = outer_d / 2. Standing on a wall: place = Pos(0, y_axis, z_axis) * Rot(90, 0, 0) *
       Pos(0, 0, -outer_d / 2) puts leaf_a below the axis and leaf_b above it, both on the +Y side. Fuse each leaf to
       its body and cut place * hinge.info["relief_a"] from the body leaf_b joins (relief_b from the other), or the
       knuckles fuse the two bodies. Keep the axis just outside the walls and bridge leaves to walls with webs.
  craft.living_hinge(width, gap, web_t, material="PP")           warns for PLA/PETG
  craft.cantilever_snap(length=None, thickness, width, undercut, material=)   strain = 1.5 t y / L^2 (computed)
       against the material's permissible strain (snap-fit guide); length None sizes the beam to it. Root fillets
       (half t) and the engagement after the catch clearance come with it. Beam along +Z, lip +X. Hanging from a lid
       with the lip pointing -Y: Pos(...) * Rot(0, 0, -90) * Rot(180, 0, 0).
  craft.lip_joint(width, length, wall, corner_r=)   the joint between a box and its lid or two case halves: ["lip"]
       for the lower shell's rim, ["rebate_cutter"] for the upper; same frame, parting plane at z = 0.
  craft.shell_lip(inset, wall, parting_z)   the same for shells of any form (a mouse, a handheld): inset(d) returns
       the outer solid moved in by d (lambda d: craft.inset_body(secs, d, tip=tip)).
  craft.annular_snap(d, undercut, height, wall)                   male bead + groove cutter, hoop strain y / d
  craft.bayonet(d, height, lugs, twist)   male and female_cutter share ONE frame: same placement for both, cutter open
       at its top; turn the male by twist - 2 deg about Z to show it locked; attach the male's top end (z = height).
  craft.dovetail(length, width, height, angle)    craft.detent(ball_d, depth)
  craft.ratchet(teeth, od)    craft.cam(base_r, lift, rise, dwell_top, fall, follower_r)  (pressure angle checked)
  craft.four_bar(ground, crank, coupler, rocker)   Grashof class, swing, transmission angle; .shapes = printable links
  craft.four_bar_pose(ground, crank, coupler, rocker, crank_deg)  A, B, C, D where the loop sits at that crank angle;
  craft.link_between(p, q, width, thickness, hole_d, z)           a link placed between two pivots (pins along Z)
  craft.gear_train(module, teeth=(14, 28, 14))      craft.planetary(module, sun, planet, planets, ring_height=)
       ring_height makes one ring for several stacked stages (a 3-stage 64:1 box: 12/12/36 three times in one ring).
       (via form.parts)
  craft.iso_fit("H7/g6", d)   craft.bearing_fit("608", "shaft")   ISO 286 limits; FDM holds ~0.15 mm, say so
Rules:
  * Every moving or mating pair has a clearance per side you can name: craft.clearance(kind, process, material).
  * Parts that rest on each other need a joint: a lip and rebate, screws in bosses, snaps or magnets. A flat butt
    joint is not one; verify() lists it as open (completeness).
  * Declare the motion: assembly() with hinge()/slide() joints and Mate() for pins and threads, so Form Studio sweeps it.
  * Put strain, ratio, centre distance and clearance in derived() with their source (Mech.derived(feature)).
  * Snap hooks bend along the layers: lay the beam flat in XY. Living hinges need PP, PE, nylon or TPU.
