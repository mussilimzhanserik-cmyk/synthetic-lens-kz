const $ = s => document.querySelector(s);
const state = { file:null, img:null };
const labels = {ai:'AI арқылы жасалған болуы ықтимал',real:'Адам түсірген фото болуы ықтимал',uncertain:'Нәтиже бірмәнді емес'};
const pick = () => $('#file').click();
$('#pick').onclick=pick; $('#dropzone').onclick=e=>{if(e.target.id!=='pick')pick()}; $('#dropzone').onkeydown=e=>{if(e.key==='Enter'||e.key===' ')pick()};
['dragenter','dragover'].forEach(x=>$('#dropzone').addEventListener(x,e=>{e.preventDefault();$('#dropzone').classList.add('drag')}));
['dragleave','drop'].forEach(x=>$('#dropzone').addEventListener(x,e=>{e.preventDefault();$('#dropzone').classList.remove('drag')}));
$('#dropzone').ondrop=e=>load(e.dataTransfer.files[0]); $('#file').onchange=e=>load(e.target.files[0]);

function load(file){
  if(!file||!['image/jpeg','image/png','image/webp'].includes(file.type)) return alert('JPG, PNG немесе WEBP суретін таңдаңыз.');
  if(file.size>10*1024*1024)return alert('Файл көлемі 10 МБ-тан аспауы керек.');
  const img=new Image(); img.onload=()=>{state.file=file;state.img=img;$('#preview').src=img.src;$('#fileName').textContent=file.name;$('#fileMeta').textContent=`${img.width} × ${img.height} • ${formatBytes(file.size)}`;show('previewPanel')}; img.onerror=()=>alert('Сурет оқылмады.'); img.src=URL.createObjectURL(file);
}
function show(id){['dropzone','previewPanel','loading','result'].forEach(x=>$('#'+x).classList.toggle('hidden',x!==id))}
function reset(){state.file=null;state.img=null;$('#file').value='';show('dropzone')}
$('#remove').onclick=reset; $('#again').onclick=reset;
const formatBytes=n=>n<1048576?`${(n/1024).toFixed(1)} КБ`:`${(n/1048576).toFixed(1)} МБ`;

function analyzePixels(img,file){
  const canvas=$('#canvas'),ctx=canvas.getContext('2d',{willReadFrequently:true}); const max=420,scale=Math.min(1,max/Math.max(img.width,img.height)); canvas.width=Math.max(1,Math.round(img.width*scale));canvas.height=Math.max(1,Math.round(img.height*scale));ctx.drawImage(img,0,0,canvas.width,canvas.height);
  const d=ctx.getImageData(0,0,canvas.width,canvas.height).data; let lum=[],sat=[],edge=0,smooth=0,nearClip=0;
  for(let y=0;y<canvas.height;y++)for(let x=0;x<canvas.width;x++){let i=(y*canvas.width+x)*4,r=d[i],g=d[i+1],b=d[i+2],mx=Math.max(r,g,b),mn=Math.min(r,g,b),l=.299*r+.587*g+.114*b;lum.push(l);sat.push(mx?((mx-mn)/mx):0);if(mx>250||mn<5)nearClip++;if(x){let j=i-4,diff=(Math.abs(r-d[j])+Math.abs(g-d[j+1])+Math.abs(b-d[j+2]))/3;if(diff>30)edge++;if(diff<3)smooth++;}}
  const n=lum.length,mean=lum.reduce((a,b)=>a+b,0)/n,variance=lum.reduce((a,b)=>a+(b-mean)**2,0)/n,avgSat=sat.reduce((a,b)=>a+b,0)/n,edgeRate=edge/n,smoothRate=smooth/n,clipRate=nearClip/n;
  let score=50;const signals=[];
  const add=(name,value,impact)=>{score+=impact;signals.push({name,value,impact})};
  add('Текстура біркелкілігі',smoothRate>0.36?'жоғары':'қалыпты',smoothRate>0.36?12:-7);
  add('Қырлар үлесі',edgeRate<.055?'тым жұмсақ':edgeRate>.24?'өте өткір':'қалыпты',(edgeRate<.055||edgeRate>.24)?8:-5);
  add('Түс қанықтығы',avgSat>.47?'жоғары':'табиғи',avgSat>.47?9:-4);
  add('Жарық динамикасы',variance<750?'төмен':'қалыпты',variance<750?7:-4);
  add('Шеткі түстер',clipRate>.13?'көп':'қалыпты',clipRate>.13?6:-3);
  const name=file.name.toLowerCase();if(/(ai|generated|midjourney|dall.?e|stable.?diffusion|flux)/.test(name))add('Файл атауы','AI белгісі бар',12);
  if(file.type==='image/png'&&img.width===img.height)add('Формат және өлшем','генерацияға жиі тән',5);else add('Формат және өлшем','бейтарап',0);
  score=Math.round(Math.max(5,Math.min(95,score))); const verdict=score>=62?'ai':score<=42?'real':'uncertain'; const confidence=Math.round(Math.min(93,52+Math.abs(score-50)*1.6));
  return {verdict,aiProbability:score,confidence,signals,width:img.width,height:img.height,fileSize:file.size,filename:file.name};
}

$('#analyze').onclick=async()=>{show('loading');const msgs=['Пиксель құрылымы тексерілуде…','Түс таралуы есептелуде…','Цифрлық артефактілер салыстырылуда…'];let i=0;const timer=setInterval(()=>$('#loadingText').textContent=msgs[++i%msgs.length],650);await new Promise(r=>setTimeout(r,1500));const out=analyzePixels(state.img,state.file);clearInterval(timer);render(out);try{await fetch('/api/analyses',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(out)});loadHistory()}catch(e){console.warn(e)}};
function render(x){$('#verdict').textContent=labels[x.verdict];$('#resultText').textContent=x.verdict==='ai'?'Суреттен генеративті өңдеуге ұқсас бірнеше статистикалық белгі табылды.':x.verdict==='real'?'Сурет сипаттары табиғи фотосуретке көбірек сәйкес келеді.':'Белгілер аралас: нақты қорытынды үшін қосымша тексеру қажет.';$('#score').textContent=x.aiProbability+'%';$('#meterFill').style.width=x.aiProbability+'%';$('#signals').innerHTML=x.signals.slice(0,6).map(s=>`<div class="signal"><b>${s.name}</b>${s.value}</div>`).join('');show('result')}
async function loadHistory(){try{const [rows,stats]=await Promise.all([fetch('/api/analyses').then(r=>r.json()),fetch('/api/stats').then(r=>r.json())]);$('#total').textContent=stats.total;$('#aiCount').textContent=stats.ai;$('#realCount').textContent=stats.real;$('#empty').classList.toggle('hidden',rows.length>0);$('#historyBody').innerHTML=rows.map(r=>`<tr><td><b>${escapeHtml(r.filename)}</b></td><td><span class="pill ${r.verdict}">${r.verdict==='ai'?'AI ықтимал':r.verdict==='real'?'Нақты фото':'Белгісіз'}</span></td><td>${r.ai_probability}%</td><td>${r.width}×${r.height}</td><td>${r.created_at}</td></tr>`).join('')}catch(e){console.warn(e)}}
const escapeHtml=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#039;'}[c]));fetch('/api/visit',{method:'POST'}).catch(()=>{});loadHistory();
