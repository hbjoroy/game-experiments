PAROS - the ground around the home in Parikia
=============================================

Unzip the whole folder, then start Paros.exe. It needs Windows 11 on Arm (Snapdragon X or similar).

Windows may say that it protected your PC, because the program is not signed:
choose "More info", then "Run anyway".

Move            W A S D            left stick
Look            mouse              right stick
Talk / use      E                  X
Run free        Shift              right trigger   (climbs walls, leaps roofs)
Jump            Space              A
Let go          X                  B
Stroll or jog   C                  press left stick
Nearer/farther  mouse wheel        D-pad
Notebook        J                  Y
Menu            Esc                Menu            (picture quality, sound, quit)

Too slow or too rough? Esc > Picture. Nothing on the screen? Start it with
    Paros.exe --rendering-driver vulkan
and if that does not help, start Paros.console.exe and keep what it writes.
It needs the computer's own graphics driver: a virtual machine without one cannot run it.
