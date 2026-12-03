import argparse
import json
from pathlib import Path
from visuals import NAMES, ROOT, video

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("page",choices=NAMES)
    p.add_argument("output",type=Path)
    p.add_argument("--seed",type=int,default=1)
    p.add_argument("--style",type=int,choices=range(3),default=0)
    p.add_argument("--song",default="dead-signal")
    args=p.parse_args()
    track=next(x for x in json.loads((ROOT/"music/catalog.json").read_text()) if x["id"]==args.song)
    video(args.page,args.seed,args.style,args.output,track)
