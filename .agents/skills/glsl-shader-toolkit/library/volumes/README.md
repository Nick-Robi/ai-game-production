# Light in participating media

Studies 01–10 each define a density field, a light source, a phase asymmetry and a scattering albedo. The camera integrates through the medium; a second integral follows each light ray to measure how much illumination reaches that point. Analytic masks describe the aperture and slats. A sphere supplies geometric occlusion in the eclipse study.

## Run

Draw a full-screen triangle. Assemble a fragment shader in this order:

1. `#version 300 es`, `precision highp float;` and `precision highp int;`.
2. [Common volume functions](lib/00_common.glsl).
3. For 21–40 insert [the experiment helpers](examples/experiment_common.glsl), then append the selected scene. For 01–20 append one numbered scene from `lib/`.
4. For 01–10 append the [single-scattering renderer](examples/render.glsl). For 11–20 append the [component renderer](examples/components.glsl). For 21–40 append the [experiment renderer](examples/experiment_render.glsl).

The following diagnostic and reference settings cover studies 01–20. Set `uResolution` in framebuffer pixels and `uTime` in seconds. `uDebug=1` displays camera transmittance from black (opaque) to white (clear). `uReference=1` increases view/light midpoint samples from 64/12 to 144/32. Hero previews use time 1.4.

## Transport in studies 01–10

Each constant-density segment transmits exp(−σₜ Δs). Its source contribution is multiplied by the incoming transmittance and by one minus the segment transmittance. The phase cosine uses the camera ray pointing into the scene and the sample-to-light vector; a positive asymmetry favours looking toward the light. Density is procedural, extinction is scalar, and RGB albedo tints scattered light. Ambient fill follows a second ray towards the sky, with 6 default or 16 reference extinction samples and a residual hemispherical fill. Dense clouds would require multiple scattering for quantitative brightness. The underwater study prescribes its surface light pattern. The interface collection separately computes caustics from geometry. [PBRT on transmittance](https://pbr-book.org/4ed/Volume_Scattering/Transmittance) · [Phase functions](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions) · [Equation of transfer](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer)

## Numerical checks

Substitute [the slab check](checks/slab.glsl) for the scene and renderer and draw 64 × 32 pixels into an unblended RGBA8 target. White is a pass. RGB check Beer transmittance, accumulated constant source radiance, and angular normalization of the phase function. All 2,048 pixels passed on Chrome WebGL2, Apple M4 / ANGLE Metal.

The table compares the default and finer integrator at 160 × 120, in display-encoded 8-bit channel levels. These differences measure sampling convergence in this model. They do not establish agreement with measured smoke or clouds.

| Study | Light or density experiment | Mean absolute error | 99th percentile |
| --- | --- | ---: | ---: |
| Backlit cumulus | Backlight samples optical depth through the procedural cumulus before it reaches each sample. | 0.465 | 4 |
| Self shadowed plume | A widening, curling smoke column attenuates its own side light and shadows the floor. | 0.187 | 5 |
| Moving oculus | A moving circular aperture projects a beam through heterogeneous fog. | 0.041 | 1 |
| Valley inversion | A shallow extinction layer follows an undulating inversion height. | 0.425 | 4 |
| Vortex ring | A noisy toroidal smoke core leaves its centre optically thinner than its rim. | 0.193 | 3 |
| Slatted window | An inclined bank of slats cuts the direct source into separate shafts. | 0.094 | 1 |
| Sweeping searchlight | A finite, sweeping conical source has inverse-square falloff with a softened source core. | 0.040 | 1 |
| Dust devil | A twisting annular dust column widens with height and absorbs blue light through its albedo. | 0.110 | 3 |
| Underwater shimmer | A prescribed moving surface irradiance pattern creates underwater shafts. | 0.376 | 2 |
| Eclipse shadow | An opaque sphere occludes camera and light rays to form an umbra in haze. | 0.037 | 1 |

## Studies 11–20

Each scene supplies RGB extinction, scattering and emission per unit distance. The renderer integrates each source independently along its own attenuated light path. It sums direct in-scattering, emission, second scattering where enabled, and the attenuated background in linear light. The per-segment integral has a transparent limit equal to the segment length, so an emitting region can remain visible at zero extinction. The twilight limb uses the Rayleigh angular distribution. The other scattering scenes use Henyey–Greenstein. [Equation of transfer](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer)

Use `uDebug=1` for linear RGB transmittance, `2` for direct scattering, `3` for emitted radiance, and `4` for second scattering. The radiance views use the beauty pass's display transform. A black component means the scene supplies no energy to that component.

| Study | What to look for | Mean difference | 99th percentile |
| --- | --- | ---: | ---: |
| [Crossed aerosol beams](lib/11_crossed_aerosol_beams.glsl) | The warm and cool cones overlap. Each source has a separate path through the aerosol. | 0.037 | 1 |
| [Chromatic extinction cells](lib/12_chromatic_extinction_cells.glsl) | The overlap transmits less light than either coloured cell alone. Inspect the transmittance view. | 0.139 | 3 |
| [Auroral curtain](lib/13_auroral_curtain.glsl) | A thin folded sheet emits green below a red fringe. Compare emission with the beauty pass. | 0.000 | 0 |
| [Soot flame](lib/14_soot_flame.glsl) | The cooler soot above the hot filaments absorbs some of their outgoing light. | 0.190 | 5 |
| [Twilight limb](lib/15_twilight_limb.glsl) | A spherical planet occludes both camera and solar rays beneath a thin, chromatically attenuating shell. | 0.020 | 1 |
| [Laser sheet billows](lib/16_laser_sheet_billows.glsl) | The scanning green sheet reveals a cross section of the billows as it moves. | 0.326 | 7 |
| [Embedded lantern](lib/17_embedded_lantern.glsl) | A finite source inside the shell illuminates its denser and thinner regions from within. | 0.417 | 4 |
| [Mist against backdrop](lib/18_mist_against_backdrop.glsl) | Warm side light on the front bank overlaps cool backlight on the rear bank. | 0.023 | 1 |
| [Shock cells](lib/19_shock_cells.glsl) | A chain of contracting and expanding emissive cells decays along the jet. | 0.002 | 0 |
| [Second scatter cloud](lib/20_second_scatter_cloud.glsl) | Switch between direct and second scattering to see the contribution that reaches the shaded lobe. | 0.216 | 2 |

The table compares default and finer sampling at 160 × 120 and time 1.4 in 8-bit display channel levels. For the cloud, fourteen directions (six axis directions weighted 1/15 each and eight diagonals weighted 3/40 each) estimate the angular integral. The finer setting increases secondary ray steps from 4 to 9 and their sun-shadow steps from 4 to 8. Both settings truncate scattering after the second event and share the same directions, so the comparison measures spatial sampling only. The aurora, flame and jet prescribe emissive structures. Their colours and densities are illustrative.

Append [the emission check](checks/emission.glsl) to the common functions and draw 64 × 32 pixels. RGB compare vacuum, thin and absorbing segments with their known integrals. Alpha checks that two contiguous half-segments give the same radiance as a whole segment.

## Studies 21–40

Set `uResolution` to the framebuffer size and `uTime` in seconds. Time scrubs the experimental parameter described below. Scenes return linear RGB radiance before a shared display transform. Some show an instrument trace, a material cross-section or an angular sky view. Set `uReference=1` for finer integration in 21, 23–25, 28, 31 and 38–40. The nebula pair also accepts `uDebug=2` for scattered light and `3` for emitted light.

| Study | What to inspect |
| --- | --- |
| [Dust sheet echo](lib/21_dust_sheet_echo.glsl) | An isolated pulse illuminates a stationary, tilted dust sheet. The delay is the excess path length relative to the direct flash, with a distant observer and light speed set to one. |
| [Two deck lidar](lib/22_two_deck_lidar.glsl) | The two peaks on the right show the monostatic return after convolution with a finite Gaussian pulse. The ordinate represents twice the range in light-travel units. The upper deck moves while the nearer peak stays fixed. |
| [Range gated fog](lib/23_range_gated_fog.glsl) | A square and a disk lie at different ranges in a fog bank with uneven backscatter. The temporal gate weights the targets and each fog sample by round-trip travel time. |
| [Pulsating dust cavity](lib/24_pulsating_dust_cavity.glsl) | A periodic source illuminates different depths of a corrugated shell at different phases. Front and rear material have different illustrative tints. |
| [Fluorescent dye](lib/25_fluorescent_dye.glsl) | The blue pump decays along each chord of a dye ellipsoid. Absorbed excitation supplies a green emission term integrated towards the viewer. Time modulates the pump down to zero. |
| [Bioluminescent wake](lib/26_bioluminescent_wake.glsl) | Pairs of decaying, spreading patches leave the stern perpendicular to the heading at each point on the hull’s track. Time integration models wake persistence. |
| [Diver colour chart](lib/27_diver_colour_chart.glsl) | Increasing depth filters ambient daylight. A local lamp sweeps over twelve coloured patches and six neutral reference patches, then switches off during part of the cycle. |
| [Off axis strobe](lib/28_off_axis_strobe.glsl) | The strobe moves sideways while aiming at a fixed ring. Only particles inside both its cone and the view ray contribute backscatter. |
| [Cirrus ice halo](lib/29_cirrus_ice_halo.glsl) | A three-band geometric-optics quadrature samples a 60° ice prism over incident impact parameters. Its minimum deviation determines the inner edge of the halo. |
| [Plate crystal sundogs](lib/30_plate_crystal_sundogs.glsl) | The same prism distribution acts in azimuth. A varying elevation spread approximates a distribution of plate tilts for a low sun. |
| [Ice plate light pillar](lib/31_ice_plate_light_pillar.glsl) | Integrate plate orientations along the camera ray. The half-vector between the light and observer selects the reflecting plates. |
| [Lunar corona](lib/32_lunar_corona.glsl) | Five droplet radii contribute circular-aperture diffraction patterns integrated over a finite lunar disk. Radius changes ring spacing and size spread softens the rings. |
| [Aircraft glory](lib/33_aircraft_glory.glsl) | Look around the moving aircraft shadow for the backscatter structure in the tabulated water-droplet phase function. |
| [Fogbow to rainbow](lib/34_fogbow_to_rainbow.glsl) | An animated mixture changes the optical fractions of two populations of water droplets. Both lookup tables sample scattering angle relative to the antisolar point. |
| [Polarized skylight](lib/35_polarized_skylight.glsl) | A rotating circular analyzer covers part of a single-scattered Rayleigh sky. The uncovered sky provides a simultaneous comparison. |
| [Milk pencil beam](lib/36_milk_pencil_beam.glsl) | Look down on a finite illuminated spot in an optically thick dish. A dipole diffusion profile predicts diffuse exitance versus radial offset from the point of illumination. |
| [Marble relief](lib/37_marble_relief.glsl) | A thickness wedge and curved ridge attenuate a moving backlight. A finite lateral blur approximates diffusion across nearby points. |
| [Nebula pair](lib/38_nebula_pair.glsl) | Dust scatters a nearby star’s light and an ionized shell emits red light. Use the component selector to separate the two along the same ray. |
| [Zodiacal dust disk](lib/39_zodiacal_dust_disk.glsl) | An observer at one astronomical unit looks through a flattened dust disk. The integral includes solar falloff, dust density and a scattering phase function. |
| [Night limb airglow](lib/40_night_limb_airglow.glsl) | Separate green and red emitting layers surround an opaque planet. The tangent view provides a longer path through each layer. |

### Models, source data and checks

The glory and fogbow tables were calculated with Scott Prahl’s miepython 3.0.2 using unpolarized sphere scattering normalized to unit integral over solid angle. RGB wavelengths are 650, 550 and 450 nm with respective real water indices of 1.331, 1.334 and 1.340. Each radius has equal number weight, so its phase density is weighted by scattering efficiency times radius squared. The glory uses radii 9.6–10.4 μm in 0.2 μm steps and covers 0–15° from backscatter. The fogbow mixes radii {4.5, 5, 5.5, 6} and {77, 79, 81, 83, 85} μm over 26–50°. Both tables use 0.1° spacing. A 256-point Gauss–Legendre integral for a 10 μm drop at 550 nm gave 0.99999999994. Three wavelengths and small discrete populations limit colour accuracy. [Prahl, scattering normalization](https://miepython.readthedocs.io/en/latest/03a_normalization.html)

The milk experiment uses a homogeneous half-space dipole with illustrative coefficients. The marble relief uses thickness-dependent attenuation and a finite disk filter. The ice halo and sundogs use geometrical prism deviation and prescribed orientation statistics. Exposure, time and length scales are chosen for inspection. [Jensen et al., subsurface transport](https://graphics.stanford.edu/~srm/publications/SG01-subsurf-abstract.html) · [National Weather Service, ice optics](https://www.weather.gov/arx/why_halos_sundogs_pillars)

To run the [numerical checks](checks/experiments.glsl), assemble the selected experiment and substitute the check for the renderer. Define `STUDY` to the scene number and set the time given in the check. The seven checks cover the two lidar peaks, near-target gating, dye path lengths and extinction with the pump off, halo contrast, the first diffraction zero, the disk quadrature’s radial second moment and milk’s radial falloff.

Observational references include [Hubble light echoes](https://science.nasa.gov/mission/hubble/science/science-highlights/seeing-light-echoes/), [NASA cloud lidar](https://espo.nasa.gov/casie/content/Statistics_of_Cloud_Optical_Properties_from_Airborne_Lidar_Measurements), [NOAA on ocean colour](https://oceanservice.noaa.gov/facts/oceanblue.html), [NOAA on bioluminescence](https://oceanservice.noaa.gov/facts/biolum.html), [ESO reflection and emission nebulae](https://www.eso.org/public/images/potw2340a/) and [ESO zodiacal light and airglow](https://www.hq.eso.org/public/images/potw1614a/).

### Optical detail and sampling

In the dye study, the pump ray intersects the ellipsoid along its tilted axis. The green emission samples that incoming path, then attenuates along the separate path to the viewer. The ice halo and sundogs apply unpolarized Fresnel transmission at both prism faces. The glory, fogbow and lunar corona use five directions across a uniform source disk, with offsets chosen to reproduce its radial second moment. These five samples approximate the finite source and retain the original three wavelength bands.

The nebula integrates attenuation from its embedded star to each scattering sample and again from the sample to the camera. The cavity and nebula attenuate their visible stars only through foreground material. In the marble relief, raking surface illumination reveals the carved ridge alongside the light transmitted through the wedge.

The table reports the larger of the two image differences at times 1.4 and 5.6 for each scene. Each comparison uses the same 240 × 180 framebuffer and display transform. Mean and 99th percentile are absolute 8-bit channel differences. They measure spatial integration for these two frames.

| Study | Mean | 99th percentile |
| --- | ---: | ---: |
| Dust sheet echo | 0.002 | 0 |
| Range gated fog | 0.016 | 1 |
| Pulsating dust cavity | 0.120 | 1 |
| Fluorescent dye | 0.002 | 0 |
| Off axis strobe | 0.076 | 2 |
| Ice plate light pillar | 0.001 | 0 |
| Nebula pair | 0.067 | 1 |
| Zodiacal dust disk | 0.007 | 0 |
| Night limb airglow | 0.000 | 0 |
