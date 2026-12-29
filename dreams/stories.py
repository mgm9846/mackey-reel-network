"""The only words shown are the question and one number per scene."""
from pathlib import Path
from hashlib import sha256
import re, random

def hashed(x):return sha256(x.encode()).hexdigest()
def norm(x):return ' '.join(re.findall(r"[a-z0-9]+",x.lower()))
def signature(x):return hashed(norm(x))
def seed(x):return int(hashed(x)[:8],16)

def story(hook,caption,comment,scenes):
    return dict(hook=hook,caption=caption,comment=comment,
                scenes=[{'weather':w,'prompt':p}for w,p in scenes])

OPENING=[
 story("it's a snow day.\nyou're 10 again.\n\nwhich room is yours?",
       "you check the school closings twice just to make sure. which number are you waking up in? ❄️",
       "that feeling when you could go back to sleep 🤍 the song is “how lucky we were” by mackey.",
       [('snow','From low down in an empty suburban street, just before dawn, a single lit amber window in a blue gabled house, soft pink sunrise tint behind tangled wires high over snowbound wooden houses, white pine branches at edges, an orange streetlamp, freshly blanketed deep snow reflecting indigo sky. Enchanted winter morning.'),
        ('snow','Small cozy cedar loft bedroom under a steep A frame. An enormous triangular glass window centered in the middle half looks out on an evergreen forest loaded with snow at sunrise. Rumpled rust tartan duvet in the foreground, an amber woven lamp and an open sketchbook. Cold blue shadows against warm logs, fairy lights.'),
        ('snow','Intimate second floor bedroom in a Brooklyn brownstone with a big wide and tall central bay window overlooking a snowy New York row house street at periwinkle dawn, a bright city skyline far off. A warm paper star lamp, snow globe, old handheld game console and heavy butter yellow quilt pulled up to the windowsill, books.'),
        ('snow','Interior of a magical hideout built into the hollow of a huge ancient oak tree, round porthole of clear glass in the middle looking out into deep powder snow falling on birch trees, a soft unmade round bed of sage velvet with two white pillows tucked against the window, mushrooms made of porcelain glowing as little amber lamps and a pile of picture books, blue shadows.'),
        ('snow','Nostalgic 2000s attic kids bedroom, under bunk bed pillow fort with a purple comforter filling the foreground framed by an arch of blankets, warm strand of tiny bulbs, a small silver CRT television quietly glowing blue, two wired game controllers, broad window behind with a snowbound neighborhood in winter twilight.'),
        ('snow','A bed inside a tiny glass dome on the Arctic tundra, puffy ivory bedding and pillows in lower third, a carafe and amber lantern to the side, floor to ceiling curved glass fills the composition, very vivid emerald aurora borealis reflecting on snow under a midnight sapphire sky above snowy peaks, near distance is a group of snow laden fir trees.')]),
 story("the hotel pool\nnever closes.\n\nwhich one at 2am?",
       "the one night nobody wanted to go back to the room. pick a pool and the friend who’d still be up at 2am 🌙",
       "for the late night swimmers 🌊 you’re hearing “how lucky we were” by mackey. it’s out now.",
       [('water','Camera almost touching the water, just ABOVE a mirror calm deep sapphire infinity pool, a tall narrow open doorway of brilliant apricot light stands impossibly alone in shallow turquoise water at the ocean horizon. Enormous lavender cotton clouds in the twilight. The doorway and warm light reflecting all the way down. Rippling water fills lower half. Dream from another life.'),
        ('water','At water level in a vast rooftop swimming pool high over midnight Tokyo, distant glowing colorful towers, one distinctive red radio mast and a deep midnight violet sky over a neon city carpet. Warm amber lanterns on the far left edge. Rich luminous blue rippling water fills the lower half, glittering coral reflections.'),
        ('water','A secret turquoise pool in a vast limestone grotto at night, one shaft of blue moonlight through the opening in the ceiling, tiny golden tea lights along winding far ledges, lush green hanging ferns. Clear aquamarine swimming pool fills lower half in front of the camera, emerald light dancing up onto the rocks.'),
        ('water','Centered view from inside an empty pool floating inside a giant glass aquarium tunnel. Swimming pool fills lower half with shimmering indigo illuminated ripples. Beyond the curving glass is the wide deep ocean, sunlight blue god rays and one giant manta ray silhouette overhead, glowing corals at either side.'),
        ('mist','An outdoor steaming thermal pool on a wooden terrace partly enclosed by a traditional Japanese inn in heavy winter, bamboo and enormous snow covered pines, a glowing paper lantern reflected in dark teal rippling hot spring filling the entire lower half of the frame. Faint wisps of steam, cool full moon and a silhouette of a volcano.'),
        ('water','A 1920s indoor hotel swimming pool at night in a majestic art deco palace, enormous symmetrical golden arched windows look out over the ocean under a crescent moon. Art deco opaline globe lamps, mosaic tiles, a palm tree off to the side, empty turquoise swimming pool fills lower half reflecting the golden arches. A place frozen in time.')]),
 story("one last drive with\nyour best friend.\n\nwhere do you stop?",
       "somehow “i’ll drop you off in five” always turned into another two hours. which stop was yours?",
       "for whoever used to sit in your passenger seat 🎧 “how lucky we were” by mackey.",
       [('rain','View straight down a wet coast road from the passenger seat behind a rain-speckled windshield, black dashboard narrow at the very bottom. Red tail lights and long crimson reflections on the wet road that curves into huge layered glowing rose and violet storm clouds at blue hour. Silhouettes of utility poles run along the coast.'),
        ('rain','Inside a very cozy all night roadside diner from 1997. Center of picture is a pair of cherry red vinyl booths at a big rain streaked window at midnight. Two pink milkshakes with cherries and a basket of fries on the silver table, mint neon light pouring in and a small glowing jukebox. No writing.'),
        ('mist','Deserted wooden seaside pier on the Jersey Shore with a warmly illuminated old Ferris wheel glowing at the end, wet wooden planks in foreground, two empty deck chairs, teal sea below, dreamy pinkish orange fog and deep blue dusk. The Ferris wheel has just closed for the night.'),
        ('stars','An open hatchback parked at the edge of a grassy mountain overlook, seen from inside the trunk surrounded by a woven blanket, two paper cups. A sea of gold town lights far below, a vast starry cobalt sky with the Milky Way over dark hills, wildflowers in foreground.'),
        ('rain','A coin operated game arcade on a rainy night one minute before closing. Intimate interior, two empty blue and scarlet driving game seats with steering wheels, CRTs glowing softly, an illuminated claw machine full of plush toys. Large rain drenched window reflecting a neon street in violet and turquoise.'),
        ('mist','Parked beside the ocean at the end of an old coastal drive, a beat up blue station wagon by an empty wooden picnic table with two steaming takeaway cups in foreground. A lighthouse shines on the distant foggy headland, soft salmon first light hitting wet sand and small waves on a beautiful deserted beach.')])
]
STYLE=(" Single full-bleed vertical photograph. Empty and still, no humans, no writing, no signage or graphics. "
       "A candid, almost impossibly beautiful place seen through a wide 23mm lens, real architectural photography, balanced exposure, very tactile surfaces and realistic scale. "
       "Immersive intimate composition with a distinct foreground and luminous atmospheric distance. "
       "Shot on fine grain motion picture film, gentle light bloom, rich shadows with detail, atmospheric perspective, soft highlight rolloff. No split panels or collage.")
def art(s):return s['prompt']+STYLE
def make_start(n):
    s=OPENING[n]
    return s | dict(id=signature(s['hook'])[:16],number=n)

