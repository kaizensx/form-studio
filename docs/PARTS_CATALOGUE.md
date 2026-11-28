# Parts catalogue

Bench › Design › **Catalogue parts** (MCP `catalogue_parts`, `form parts catalogue`) lists every standard and maker
part. The ISO families are described in docs/FEATURES.md (Standard parts). The maker families below are
parametric models dimensioned from the maker's drawing or datasheet; the numbers live in
`form/parts_data/maker.toml`, each with the document, where on it, and the date it was read. A value no document
gave is marked **assumed** with the reason, and the table says which. Nothing is interpolated, and no part number or
price is made up: designations carry a maker's model number only where its document prints it.

Models are envelopes for fit and layout: the outline, the mounting features and what the mating cut needs follow
the document; inner detail (balls, windings, the components on a board) is not modelled, and each part says so.

## Placing a part

Pick a hole or a flat face in Annotate, open Catalogue parts, pick the part and **Place on the picked point**. One
revision: the mating cut (screw clearance holes, insert pockets, a pilot pocket, a servo cut-out, a double-D panel
hole...) is cut into the design as a feature of its source, the part is recorded as purchased with its designation
and its document in the parts list, and its fit is checked on the B-rep. A part whose document lacks a number the
cut needs refuses the cut and asks for it (a NEMA 14's hole spacing: option `hole_spacing`).

## Vendor STEP files

A STEP the person attached (McMaster-Carr, MISUMI or another supplier) becomes a part with `catalogue_parts`
action `attach_step` or `form parts attach`: copied into the studio's data by its SHA-256, with the link and the
date it was attached. Its part number appears only when the person gave one, and it never has a price. A vendor
file brings no mating table: cut its hole with a feature.

## Maker families

| Family | Sizes | Documents (read 2026-11-28) | Assumed |
|---|---|---|---|
| Stepper motor (NEMA frame) | 8, 11, 14, 17, 23 | 17 and 23: NEMA ICS 16 as in Standard parts; [ST2018S0604-A datasheet drawing](https://www.nanotec.com/fileadmin/files/Datenblaetter/Schrittmotoren/ST2018/ST2018S0604-A.pdf) (Nanotec Electronic GmbH & Co. KG); [ST2818L1404-A datasheet drawing](https://www.nanotec.com/fileadmin/files/Datenblaetter/Schrittmotoren/ST2818/L/ST2818L1404-A.pdf) (Nanotec Electronic GmbH & Co. KG); [14HS10-0404S and 14HS14-1254H datasheets](https://www.omc-stepperonline.com/download/14HS10-0404S.pdf) (STEPPERONLINE) | 14 thread_depth, 14 pilot_d, 14 hole_spacing (not read: yours), 14 pilot_h (not read: yours), 14 shaft_d (not read: yours) |
| Aluminium T-slot profile | 3030, 4040 | [Aluminum Extrusions (HFS6 Series), catalogue pp. 2722-2723](https://us.misumi-ec.com/pdf/fa/2019/2019_US_2722.pdf) (MISUMI USA); [40x40 Aluminum Extrusion - 8 Series, Base 40 (HFS8-4040)](https://us.misumi-ec.com/vona2/detail/110302689860/) (MISUMI USA) | 3030 slot_depth, 4040 centre_bore, 4040 slot_depth |
| T-slot nut (pre-assembly) | HNTT6-M3, HNTT6-M4, HNTT6-M5, HNTT6-M6, HNTT8-M4, HNTT8-M5, HNTT8-M6, HNTT8-M8 | [Pre-Assembly Insertion Nuts for HFS6 Series, catalogue p. 2756](https://us.misumi-ec.com/pdf/fa/2019/2019_US_2756.pdf) (MISUMI USA); [Pre-Assembly Insertion Nuts, Standard, for HFS8 Series, catalogue p. 2796](https://us.misumi-ec.com/pdf/fa/2019/2019_US_2796.pdf) (MISUMI USA) | none |
| Corner bracket for T-slot profile | HBLFSN6, HBLFSN8 | [Tabbed Brackets (HFS6 Series), Reversal Tabbed Brackets, catalogue p. 2735](https://us.misumi-ec.com/pdf/fa/2019/2019_US_2734.pdf) (MISUMI USA); [Tabbed Brackets, HFS8 Series, Reversal Tabbed Brackets, catalogue p. 2777](https://us.misumi-ec.com/pdf/fa/2019/2019_US_2776.pdf) (MISUMI USA) | HBLFSN6 hole_a, HBLFSN6 hole_b, HBLFSN6 wall, HBLFSN8 hole_a, HBLFSN8 hole_b, HBLFSN8 wall |
| Miniature linear rail (HIWIN MGN) | MGN7, MGN9, MGN12, MGN15 | [Linear guideway MG series, tables 3.79 (blocks) and 3.81 (rails)](https://www.lineairegeleiding.nl/wp-content/uploads/2023/09/Hiwin_MG.pdf) (HIWIN GmbH) | none |
| Miniature linear guide block (HIWIN MGN) | MGN7C, MGN7H, MGN9C, MGN9H, MGN12C, MGN12H, MGN15C, MGN15H | [Linear guideway MG series, tables 3.79 (blocks) and 3.81 (rails)](https://www.lineairegeleiding.nl/wp-content/uploads/2023/09/Hiwin_MG.pdf) (HIWIN GmbH) | none |
| Miniature deep-groove ball bearing (68 series) | 683, 684, 685, 686, 687, 688, 689 | [Miniature ball bearings in chrome steel](https://www.smbbearings.com/products/miniature-bearings.html) (SMB Bearings Ltd); [Miniature and Small Size Ball Bearings (catalogue 2203/E, section b03)](https://www.ntnglobal.com/en/products/catalog/pdf/2203E_b03.pdf) (NTN Corporation); [Miniature Ball Bearings, CAT. No. E126h](https://www.nsk.com/content/dam/nsk/common/catalogs/ctrgPdf/bearings/e126h.pdf) (NSK Ltd.) | none |
| GT2 idler pulley (with bearing) | 20T-5, smooth-5 | [POWGE GT2 20T toothed idler pulley with bearing for 6 mm belt, 5 mm bore](https://www.hta3d.com/en/powge-gt2-20t-toothed-idler-pulley-with-bearing-for-6-mm-belt,-5-mm-bore) (HTA3D); [GT2 Ball Bearing Idler (Smooth) 5 mm bore](https://www.zyltech.com/aluminum-2gt-gt2-timing-belt-ball-bearing-idler-smooth/) (ZYLtech Engineering, LLC) | smooth-5 belt_w |
| Board outline (maker's mechanical drawing) | rpi4, rpi5, rpizero2w, uno, nano, esp32-devkitc, pico, usbc-4090 | [Raspberry Pi 4 mechanical drawing](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf) (Raspberry Pi Ltd); [Drawing: Raspberry Pi 5](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf) (Raspberry Pi Ltd); [Raspberry Pi Zero 2 W mechanical drawing](https://datasheets.raspberrypi.com/rpizero2/raspberry-pi-zero-2-w-mechanical-drawing.pdf) (Raspberry Pi Ltd); [Arduino UNO R4 Minima product reference manual (ABX00080), section 11 Mounting Holes And Board Outline](https://docs.arduino.cc/resources/datasheets/ABX00080-datasheet.pdf) (Arduino); [Arduino Nano product reference manual (A000005), section 6 Mechanical Information](https://docs.arduino.cc/resources/datasheets/A000005-datasheet.pdf) (Arduino); [ESP32-DevKitC V4 dimensions](https://dl.espressif.com/dl/schematics/esp32_devkitc_v4_dimensions.pdf) (Espressif Systems); [Raspberry Pi Pico Datasheet, section 2, Figure 3](https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf) (Raspberry Pi Ltd); [Adafruit USB Type C Breakout Board - Downstream Connection, rev B board file and product page 4090](https://github.com/adafruit/Adafruit-USB-C-Downstream-Breakout) (Adafruit Industries) | rpi4 hole_d, rpi4 thickness, rpi5 corner_r, rpi5 height, rpi5 thickness, rpizero2w hole_d, rpizero2w corner_r, rpizero2w height, rpizero2w thickness, uno corner_r, esp32-devkitc thickness, esp32-devkitc height, pico height, usbc-4090 thickness |
| Hobby servo (TowerPro) | SG90, MG996R | [Tower Pro SG90 Mini Servo (37-1330), distributor copy of the maker's drawing](https://static.rapidonline.com/pdf/37-1330t.pdf) (Rapid Electronics); [MG996R High Torque Metal Gear Dual Ball Bearing Servo (distributor-hosted copy)](https://www.electronicoscaldas.com/datasheet/MG996R_Tower-Pro.pdf) (Electronicos Caldas) | SG90 height, SG90 tab_t, MG996R tab_t |
| Fan (axial 4010, blower 5015) | 4010, 5015 | [Specification for Approval MF40100V1-1000U-A99 (D04114150G-02)](https://www.sunonusa.com/wp-content/uploads/2026/05/MF40100V1-1000U-A99-D04114150G-02-1.pdf) (Sunonwealth Electric Machine Industry Co.); [DC Blowers B5015 series](https://www.mechatronics.com/pdf/B5015.pdf) (Mechatronics Inc.) | none |
| Micro switch (Omron basic switch) | SS-5, D2F | [SS Subminiature Basic Switch, Cat. No. B032-E1-14](https://omronfs.omron.com/en_US/ecb/products/pdf/en-ss.pdf) (OMRON Corporation); [Ultra Subminiature Basic Switch D2F, Cat. No. B036-E1-12](https://omronfs.omron.com/en_US/ecb/products/pdf/en-d2f.pdf) (OMRON Corporation) | D2F height |
| Tactile push button (Omron B3F) | B3F-1000, B3F-4000 | [Tactile Switch B3F, Cat. No. A070-E1-08](https://omronfs.omron.com/en_US/ecb/products/pdf/en-b3f.pdf) (OMRON Corporation) | none |
| DC barrel jack | PJ-002A, PJ-011B | [PJ-002A DC Power Jack datasheet](https://www.cuidevices.com/product/resource/pj-002a.pdf) (Same Sky); [PJ-011B DC Power Jack datasheet](https://sameskydevices.com/product/resource/pj-011b.pdf) (Same Sky) | none |

Heat-set inserts by size, LM8UU/LM10UU bushings, 8 mm rods, GT2 pulleys, 2020/2040 V-Slot with T-nuts and
the 6xx/60xx/62xx bearings are the Standard parts families (docs/FEATURES.md).
