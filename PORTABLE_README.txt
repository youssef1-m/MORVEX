MORVEX - photo to 3D, offline
=============================

1. Unzip this whole folder somewhere with about 4 GB free (Desktop is fine).
   Do not move single files out of it.
2. Double-click MORVEX.bat (or run.bat). A window opens.
3. Choose a photo, drag a box around the object, press Convert.
4. Results appear in the output folder: .glb, .obj, .stl and a preview image.

No installer. No admin rights. No Python needed on your machine.
No internet needed: the model weights are already inside the weights folder.

What it is good at: simple, matte, well-lit objects that fill the frame.
What it fails at: detailed figurines, glossy or transparent plastic, busy
backgrounds. One photo cannot show the back of an object; that part is a guess.

If Windows shows a warning about an unknown publisher, that is because the
program is not code-signed; choose "More info" then "Run anyway".

Licences
--------
MORVEX's own code is MIT (app\LICENSE). This folder also contains Blender as a Python module
(bpy 4.2, GPL-3.0, in python\Lib\site-packages\bpy) which writes the .blend and .fbx files, and
the OpenMVS 2.4 executables (AGPL-3.0, in openmvs\) which the multi-photo dense path runs. Every
component and its source link is listed in app\THIRD_PARTY_NOTICES.md, and the full licence texts
are in the LICENSES folder next to this file. They travel with the download on purpose.
