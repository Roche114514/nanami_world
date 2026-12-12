"""Rebuild the transparent valley sprite sheet from the native canvas artwork."""
import argparse
import base64
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parents[1] / "web"
ASSETS = WEB / "assets"


def export(preview):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        try:
            page = browser.new_page(viewport={"width": 1120, "height": 1270})
            page.add_script_tag(path=WEB / "js" / "valley_art.js")
            sheet = page.evaluate("""() => {
              const assets=ValleyArt.catalogue();
              const canvas=document.createElement("canvas");
              canvas.width=556; canvas.height=442;
              const ctx=canvas.getContext("2d");
              const sprites={};
              function put(name,x,y,footprint=[1,1]){
                const img=assets[name];
                sprites[name]={x,y,w:img.width,h:img.height,anchor_x:.5,anchor_y:1,footprint};
                ctx.drawImage(img,x,y);
              }
              ["home","cafe","arcade"].forEach((role,i)=>{
                put(role+"_day",8+92*i,6,[5,4]);
                put(role+"_night",8+92*i,77,[5,4]);
                put(role+"_sign",8+32*i,211);
              });
              ["oak","lime","blossom","fir"].forEach((name,i)=>put(name,8+i*38,150,[1,1]));
              for(let i=0;i<4;i++) put("flowers_"+i,8+i*22,192);
              put("bridge",165,155,[1,2]);
              put("plaza",166,208);
              put("sun",199,153,[5,5]);
              put("rock",109,207); put("moss",136,207);
              ["camp","hut","farm","warehouse","kitchen","market"].forEach((role,i)=>{
                const y=6+Math.floor(i/3)*142, x=284+92*(i%3);
                put(role+"_day",x,y,[5,4]);
                put(role+"_night",x,y+71,[5,4]);
              });
              ["wood","stone","trade","depot"].forEach((key,i)=>put("site_"+key,8+i*38,248));
              for(let i=0;i<3;i++)put("scaffold_"+i,8+i*92,292,[5,4]);
              ["linen","bench","coffee","bar","lunch","dining","sacks","stock"].forEach((item,i)=>{
                const name="room_"+item, img=assets[name];
                put(name,284+(i%4)*40,294+Math.floor(i/4)*36,[img.width/16,img.height/16]);
              });
              put("room_mat",448,298,[3,2]); put("room_runner",510,298,[2,3]);
              ["studio","hall"].forEach((role,i)=>{
                put(role+"_day",8+184*i,370,[5,4]);
                put(role+"_night",100+184*i,370,[5,4]);
              });
              if(Object.keys(sprites).length!==Object.keys(assets).length)throw new Error("missing sprites");
              document.body.appendChild(canvas);
              return {sprites,w:canvas.width,h:canvas.height,url:canvas.toDataURL()};
            }""")
            if preview:
                page.add_style_tag(content="""
                    body{margin:0; background:#1c262b; color:#ffdb95; font:700 22px system-ui}
                    canvas{display:block; width:980px; image-rendering:pixelated; margin:auto}
                    header{padding:20px 92px 0; display:flex; justify-content:space-between}
                    small{color:#8ab9af;letter-spacing:3px; font:15px monospace}
                """)
                page.evaluate("""n => document.body.insertAdjacentHTML("afterbegin",
                  "<header>晨光山谷　·　像素图集 <small>16 PX　/　"+n+" SPRITES</small></header>")""",
                              len(sheet["sprites"]))
                page.set_viewport_size({"width":1120, "height":850})
                page.screenshot(path=preview)
        finally:
            browser.close()
    image = base64.b64decode(sheet.pop("url").split(",", 1)[1])
    (ASSETS / "atlas_valley.png").write_bytes(image)
    manifest = ASSETS / "atlas_manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["atlases"]["valley"] = {"file": "assets/atlas_valley.png", **sheet}
    manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", type=Path)
    export(parser.parse_args().preview)
