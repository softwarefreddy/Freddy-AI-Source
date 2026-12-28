"""Deterministic authenticated owner-only routing. No model-generated tool calls."""
import re, urllib.parse
CAPABILITIES="Freddy can use installed local tools: Song Studio (music/audio), photo and video generation, SEO Centre, saved media and music, workspace notes/tasks, print quote calculator, voice/settings, PC Help on supported desktops, streaming controls, and Update Centre. Direct commands such as 'create a photo of a robot', 'add a note: check supplies', or 'open Song Studio' work. Optional engines must be installed; external, destructive and system-changing actions require their normal confirmation."
PANELS={
'song studio':'song','music studio':'music','beat studio':'music','photo studio':'photo','photo maker':'photo','image studio':'photo','video studio':'video','media gallery':'media','media library':'media','photo library':'photo','saved photos':'photo','video library':'videos','saved videos':'videos','saved songs':'song','song library':'song','music library':'music','workspace':'workspace','notes':'workspace','tasks':'workspace','task board':'workspace','quote calculator':'quote','print calculator':'quote','quote studio':'quote','seo centre':'seo','seo center':'seo','seo audit':'seo','webmaster':'seo','settings':'settings','voice settings':'voice','realistic voices':'voice','voices':'voice','pc help':'pc','computer help':'pc','performance settings':'performance','ai models':'performance','model settings':'performance','model routing':'performance','muse':'performance','muse ai':'performance','update centre':'update','update center':'update','updates':'update','tiktok':'tiktok','tiktok live':'tiktok','tiktok studio':'tiktok','twitch':'twitch','facebook live':'facebook','streaming studio':'streaming','cohost':'streaming','music links':'musiclinks'}
def normalize(text):
 s=text.strip()
 s=re.sub(r'^(?:hey\s+)?freddy\b[\s,:!.]*','',s,flags=re.I)
 return re.sub(r'^(?:please\s+|(?:can|could|would|will)\s+(?:you|u|we)\s+|i\s+(?:want|need)\s+(?:you|u)\s+to\s+)+','',s,flags=re.I).strip()
def parse(text):
 s=normalize(text);low=s.lower().strip(' .?!')
 if re.search(r'^(?:i want (?:it|freddy|you) to use (?:all |the )*(?:built.in )?tools|(?:can you )?access tools(?: like .+)?|(?:can you )?use all (?:the |your )?tools)(?: in (?:the |this )?program)?[.!?]*$', text.strip(),re.I) or re.fullmatch(r'(?:what (?:tools|features|capabilities) (?:do you have|can you use)|what can you do|(?:use|list|show|tell me about) (?:all (?:your |the )?)?(?:built.in )?(?:tools|features|capabilities)|are you text.only|can you do more than text|can you generate (?:images|photos|videos|music))',low):return {'kind':'capabilities'}
 p=re.fullmatch(r'(?:open|show(?: me)?|launch|use|access|go to|view|bring up)\s+(?:the |my )?(.+)',low)
 if p and p[1] in PANELS:return {'kind':'panel','panel':PANELS[p[1]],'name':p[1]}
 # Strict verb + noun: do not capture questions about how to create art.
 m=re.match(r'^(?:create|make|generate|render|draw)\s+(?:me\s+|for me\s+)?(?:a |an |the )?(?:photo|image|picture|artwork)\s+(?:of|showing|depicting|for)\s+(.+)$',s,re.I|re.S)
 if m and len(m[1])<=1000:return {'kind':'photo','text':m[1].strip()}
 m=re.match(r'^(?:create|make|generate|render)\s+(?:me\s+|for me\s+)?(?:a |an |the )?(?:(narrated|ai|animated) )?video\s+(?:of|about|showing|for)\s+(.+)$',s,re.I|re.S)
 if m and len(m[2])<=500:return {'kind':'video','text':m[2].strip()}
 m=re.match(r'^(?:add|save|create)\s+(?:a |an |my )?(note|task)\s*[:\-]\s*(.+)$',s,re.I|re.S)
 if m and len(m[2])<=12000:return {'kind':'workspace','item':m[1].lower(),'text':m[2].strip()}
 m=re.fullmatch(r'(?:run |start |do |perform )?(?:an? )?(?:seo audit|audit website|audit)\s+(?:of |for |on )?(https?://[^\s]+)',s,re.I)
 if m:
  try:
   u=urllib.parse.urlsplit(m[1])
   if u.hostname and not u.username and not u.password and not u.query and not u.fragment:return {'kind':'seo','text':m[1]}
  except ValueError:pass
  return {'kind':'panel','panel':'seo','name':'SEO Centre'}
 m=re.match(r'^(?:delete|remove|uninstall|update|install|buy|purchase|send|publish|post|fix|repair|change)\b',low)
 if m:
  for name,panel in sorted(PANELS.items(),key=lambda x:-len(x[0])):
   if re.search(r'\b'+re.escape(name)+r'\b',low):return {'kind':'confirm','panel':panel,'name':name}
 return None
def execute(app,cmd):
 k=cmd['kind']
 if k=='capabilities':return CAPABILITIES,{}
 if k=='panel':
  return 'Requested '+cmd['name']+' panel. If this client cannot open it automatically, select it from the menu.',{'panel':cmd['panel']}
 if k=='confirm':return 'Review the requested action in '+cmd['name']+'. Nothing has been changed; use its confirmation controls.',{'panel':cmd['panel']}
 if k=='seo':
  return 'The SEO Centre is prepared for this public URL. Confirm the audit in its panel before requests are sent.',{'panel':'seo','text':cmd['text']}
 if k=='workspace':
  r=app.workspace.action('save',{'kind':cmd['item'],'title':cmd['text'].splitlines()[0][:140],'text':cmd['text']})
  return 'Saved a private '+cmd['item']+' in Workspace.',{'panel':'workspace','id':r.get('id')}
 if k=='photo':
  r=app.action('/api/photo/start',{'prompt':cmd['text'],'size':'square','steps':25})
  return 'Started a local photo generation job. Follow its progress in Photo Studio; the image is not ready yet.',{'panel':'photo','id':r['id'],'text':cmd['text']}
 if k=='video':
  r=app.action('/api/video/start',{'topic':cmd['text'],'kind':'narrated'})
  return 'Started a local narrated-video job. Follow its progress in Video Studio; the video is not ready yet.',{'panel':'video','id':r['id'],'text':cmd['text']}
 raise ValueError('Unknown tool')
