from mixer_control import set_mixer
import time

# Turn mixer ON
set_mixer(1)

time.sleep(3)

# Turn mixer OFF
set_mixer(0)