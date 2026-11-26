"""Draws the app's own flat illustrations into static/img:  python build_art.py"""
import os
os.chdir(os.path.dirname(os.path.abspath(__file__))); os.makedirs("static/img", exist_ok=True)
def g(x,y,s,body,r=0): return f'<g transform="translate({x} {y}) scale({s/100}) rotate({r} 50 50)">{body}</g>'
L='stroke-linecap="round" stroke-linejoin="round" fill="none"'
leaf='<path d="M15 80C10 35 45 12 85 15C88 58 60 88 15 80Z" fill="#66bb6a"/><path d="M18 78L68 32" stroke="#2e7d32" stroke-width="5" '+L+'/>'
apple='<path d="M50 30C30 14 8 30 12 55C16 80 34 94 50 84C66 94 84 80 88 55C92 30 70 14 50 30Z" fill="#e53935"/><path d="M50 30C50 20 53 12 60 8" stroke="#6d4c41" stroke-width="6" '+L+'/><path d="M56 20C64 6 80 8 82 10C78 22 66 26 56 20Z" fill="#43a047"/><ellipse cx="30" cy="48" rx="6" ry="11" fill="#fff" opacity=".35"/>'
orange='<circle cx="50" cy="50" r="42" fill="#fb8c00"/><circle cx="50" cy="50" r="34" fill="#ffe0b2"/><g fill="#ffa726">'+''.join(f'<path d="M50 50L50 20A30 30 0 0 1 71 29Z" transform="rotate({a} 50 50)"/>' for a in range(0,360,60))+'</g><circle cx="50" cy="50" r="5" fill="#fff3e0"/>'
banana='<path d="M14 30C18 66 52 86 90 66C86 60 80 60 74 58C52 62 34 48 28 22Z" fill="#fdd835"/><path d="M14 30L28 22L24 12L16 16Z" fill="#8d6e63"/><path d="M24 40C36 62 56 70 78 62" stroke="#f9a825" stroke-width="4" '+L+'/>'
carrot='<path d="M62 30C78 40 74 52 62 60L16 92C12 94 8 90 10 86L40 40C46 28 54 24 62 30Z" fill="#fb8c00"/><path d="M60 30C58 12 66 6 70 6C74 16 68 26 60 30ZM64 32C76 14 90 18 92 22C84 34 74 36 64 32Z" fill="#43a047"/><path d="M36 54L46 60M28 68L36 73" stroke="#e65100" stroke-width="4" '+L+'/>'
broccoli='<path d="M42 52H58L62 90H38Z" fill="#9ccc65"/><g fill="#2e7d32"><circle cx="30" cy="42" r="19"/><circle cx="52" cy="28" r="23"/><circle cx="74" cy="43" r="18"/><circle cx="52" cy="50" r="17"/></g>'
bowl='<path d="M10 50H90C90 74 72 88 50 88C28 88 10 74 10 50Z" fill="#00897b"/><path d="M16 50C18 30 34 26 40 32C46 20 62 22 66 32C76 28 86 36 84 50Z" fill="#fff"/><g fill="#43a047"><circle cx="36" cy="40" r="5"/><circle cx="62" cy="42" r="4"/></g><circle cx="50" cy="38" r="4" fill="#e53935"/>'
thali='<circle cx="50" cy="50" r="48" fill="#cfd8dc"/><circle cx="50" cy="50" r="42" fill="#eceff1"/><ellipse cx="50" cy="64" rx="24" ry="17" fill="#fff"/><g fill="#d7ccc8"><circle cx="42" cy="62" r="2"/><circle cx="55" cy="68" r="2"/><circle cx="58" cy="58" r="2"/></g>'+''.join(f'<circle cx="{x}" cy="{y}" r="13" fill="#b0bec5"/><circle cx="{x}" cy="{y}" r="10" fill="{c}"/>' for x,y,c in ((24,38,"#fbc02d"),(50,23,"#e64a19"),(76,38,"#7cb342")))
egg='<path d="M50 8C70 8 86 42 86 60C86 80 70 92 50 92C30 92 14 80 14 60C14 42 30 8 50 8Z" fill="#fff8e1"/><circle cx="50" cy="60" r="19" fill="#ffb300"/>'
milk='<path d="M26 12H74L68 90H32Z" fill="#e3f2fd" stroke="#90caf9" stroke-width="4"/><path d="M29 34H71L67 86H33Z" fill="#fff"/>'
dumbbell='<path d="M28 50H72" stroke="#455a64" stroke-width="10" '+L+'/><g fill="#8e24aa"><rect x="8" y="28" width="12" height="44" rx="5"/><rect x="21" y="20" width="12" height="60" rx="5"/><rect x="67" y="20" width="12" height="60" rx="5"/><rect x="80" y="28" width="12" height="44" rx="5"/></g>'
bike='<g stroke="#1565c0" stroke-width="5" '+L+'><circle cx="22" cy="68" r="18"/><circle cx="78" cy="68" r="18"/><path d="M22 68L38 40H66L50 68H22M38 40L50 68M66 40L78 68M66 40L62 28H72M32 36H44"/></g>'
runner='<circle cx="62" cy="14" r="10" fill="#ffb74d"/><g stroke-width="10" '+L+'><path d="M56 32L44 58" stroke="#ef5350"/><path d="M55 34L72 46L86 40M53 34L36 34L28 48" stroke="#ffb74d" stroke-width="7"/><path d="M44 58L62 70L58 90M44 58L32 76L12 78" stroke="#1e3a5f"/></g>'
yoga='<circle cx="50" cy="18" r="10" fill="#ffb74d"/><path d="M40 34H60L64 64H36Z" fill="#26a69a"/><g stroke-width="7" '+L+'><path d="M42 38L24 54L38 62M58 38L76 54L62 62" stroke="#ffb74d"/><path d="M16 80C34 62 56 90 84 76M84 80C66 62 44 90 16 76" stroke="#1e3a5f" stroke-width="10"/></g>'
heart='<path d="M50 88C22 68 8 52 8 34C8 20 18 12 30 12C39 12 46 17 50 25C54 17 61 12 70 12C82 12 92 20 92 34C92 52 78 68 50 88Z" fill="#ef5350"/><path d="M14 48H34L42 32L54 66L62 48H86" stroke="#fff" stroke-width="6" '+L+'/>'
person='<circle cx="50" cy="30" r="20" fill="#ffb74d"/><path d="M30 28C30 6 70 6 70 28C60 18 44 22 30 28Z" fill="#4e342e"/><path d="M16 94C16 66 32 54 50 54C68 54 84 66 84 94Z" fill="#00897b"/>'
calendar='<rect x="10" y="16" width="80" height="74" rx="10" fill="#fff"/><path d="M10 26C10 20 14 16 20 16H80C86 16 90 20 90 26V36H10Z" fill="#e53935"/><path d="M28 8V24M72 8V24" stroke="#455a64" stroke-width="7" '+L+'/><g fill="#b0bec5">'+''.join(f'<rect x="{20+c*17}" y="{45+r*14}" width="10" height="8" rx="2"/>' for r in range(3) for c in range(4))+'</g><path d="M52 66L60 74L76 54" stroke="#2e7d32" stroke-width="8" '+L+'/>'
chart='<g fill="#fff"><rect x="12" y="55" width="18" height="35" rx="4" opacity=".7"/><rect x="41" y="35" width="18" height="55" rx="4" opacity=".85"/><rect x="70" y="15" width="18" height="75" rx="4"/></g>'
def svg(w,h,body,extra=''): return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" {extra}>{body}</svg>'
def save(n,s): open(f'static/img/{n}.svg','w').write(s)
def scene(items):
    dots=''.join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#fff" opacity=".14"/>' for x,y,r in ((70,70,62),(200,60,55),(300,95,40)))
    return svg(360,150,dots+''.join(g(*i) for i in items))
save('me',scene([(28,18,112,person),(150,28,76,heart),(238,66,70,apple),(292,14,52,leaf)]))
save('log',scene([(18,14,122,thali),(142,62,76,bowl),(150,6,52,egg),(222,18,64,milk),(262,62,82,runner)]))
save('today',scene([(18,20,112,runner),(138,12,70,apple),(176,70,74,orange),(250,22,96,chart),(212,6,44,leaf)]))
save('plan',scene([(24,18,112,calendar),(142,60,80,broccoli),(206,14,78,carrot),(268,66,76,banana),(150,4,50,leaf)]))
save('hero',svg(520,320,'<circle cx="260" cy="160" r="150" fill="#fff" opacity=".12"/>'+''.join(g(*i) for i in ((160,60,200,thali),(30,30,100,apple),(396,24,96,carrot),(20,180,120,runner),(400,190,100,broccoli),(290,235,82,banana),(150,240,74,orange),(240,4,64,heart),(110,130,54,leaf),(380,128,70,dumbbell)))))
# page wallpaper: foods and activities, kept faint so text stays easy to read
tile=[(14,18,58,apple,-12),(150,8,66,bike,0),(276,30,54,carrot,10),(70,112,56,dumbbell,-18),(204,108,52,orange,0),(310,150,58,yoga,0),
      (16,206,60,runner,0),(128,212,54,broccoli,8),(236,226,58,banana,-10),(84,306,50,bowl,0),(186,318,46,egg,14),(286,310,58,heart,-8),(8,320,40,leaf,30),(100,40,34,leaf,-40)]
save('pattern',svg(380,380,'<g opacity=".13">'+''.join(g(x,y,s,b,r) for x,y,s,b,r in tile)+'</g>','width="380" height="380"'))
# header strip
save('header',svg(1200,120,'<g opacity=".22">'+''.join(g(x,y,s,b,r) for x,y,s,b,r in ((20,22,76,apple,-10),(120,48,62,carrot,0),(205,10,60,orange,0),(290,52,64,runner,0),(850,48,64,bike,0),(940,12,60,broccoli,0),(1025,50,62,banana,-8),(1110,16,66,dumbbell,-20)))+'</g>','preserveAspectRatio="xMidYMid slice"'))
