// 周深数据看板。数据在 data/ 里，由 GitHub Actions 每小时更新；这里只负责读取和显示。
const dash = (() => {
  const files = {
    global_rank: 'rank', itunes_raw: 'itunes', itunes_albums: 'itunes_albums', itunes_page: 'itunes_page', ww_itunes: 'ww_itunes', metric_history: 'metrics', records: 'records',
    platforms: 'platforms', spotify_charts: 'spotify_charts', other_charts: 'other_charts', enough_streams: 'enough_streams', knife_streams: 'knife_streams',
    something_streams: 'something_streams', headlights_streams: 'headlights_streams', smile_streams: 'smile_streams', dumb_streams: 'dumb_streams',
    song_history: 'song_history', spotify_top: 'spotify_top', popular: 'popular', videos: 'videos', tme_history: 'tme_history', domestic: 'domestic', meta: 'meta', shots: 'shots', uni_songs: 'uni_songs', qq_favs: 'qq_favs',
  };
  const store = {}, calcs = {}, draws = [], lists = {};
  let params = {}, memo = {}, loadedAt = 0;
  // 每次都向服务器确认有没有新文件；断网时浏览器会用上次的副本
  const read = async name => {
    const url = `data/${name}.json`;
    let r;
    try { r = await fetch(url, { cache: 'no-cache' }); } catch (e) { r = await fetch(url, { cache: 'force-cache' }); }
    if (!r.ok) throw new Error(`${url} ${r.status}`);
    return r.json();
  };
  const iso = t => new Date(t * 1000).toISOString();
  // 近 7 天最高：名次没变的时段只存首尾两点，所以跨进 7 天内的那一段也算
  const best7 = r => {
    const week = Date.now() - 7 * 864e5;
    const v = r.points.filter(([t]) => t * 1000 >= week).map(([, k]) => k);
    if (r.seed7 && Date.now() < new Date(r.seed7.until)) v.push(r.seed7.rank);
    const ok = v.filter(k => k != null);
    return ok.length ? Math.min(...ok) : null;
  };
  const prepare = () => {
    if (store.itunes_raw) store.itunes_all = [...store.itunes_raw, ...(store.itunes_albums || [])].flatMap(s => s.points.map(([t, rank]) => ({ song: s.song, region: s.region, at: iso(t), rank })));
    for (const k of ['other_charts', 'spotify_charts']) if (store[k]) store[k].forEach(r => { r.best7_rank = best7(r); });
  };
  const data = id => {
    if (id in store) return { status: 'ok', data: store[id] };
    const c = calcs[id];
    if (!c) return { status: loadedAt ? 'error' : 'loading', data: [] };
    if (!(id in memo)) {
      const inputs = c.inputs.map(data), bad = inputs.find(x => x.status !== 'ok');
      memo[id] = bad ? { status: bad.status, data: null } : { status: 'ok', data: c.fn(...inputs.map(x => x.data)) };
    }
    return memo[id];
  };
  const run = d => document.querySelectorAll(`[data-draw="${d.name}"]`).forEach(e => {
    try { d.fn(e); } catch (x) { console.error(d.name, x); e.textContent = '—'; }
  });
  const redraw = () => { memo = {}; draws.forEach(run); };
  const loadList = async id => { if (id && !lists[id]) { try { lists[id] = await read(`lists/${id}`); } catch (e) { console.error(e); } } };
  const load = async () => {
    await Promise.all(Object.entries(files).map(async ([k, name]) => { try { store[k] = await read(name); } catch (e) { console.error(e); } }));
    loadedAt = Date.now();
    prepare();
    const newest = (store.global_rank || []).filter(r => r.list).at(-1);
    await Promise.all([loadList(newest && newest.id), loadList(params.snap)]);
    redraw();
  };
  const start = () => {
    load();
    let w = innerWidth, timer;
    addEventListener('resize', () => { if (innerWidth === w) return; w = innerWidth; clearTimeout(timer); timer = setTimeout(redraw, 150); });
    // 从桌面图标切回来时，如果已经放了 5 分钟以上就重新读取
    const again = () => { if (!document.hidden && Date.now() - loadedAt > 3e5) load(); };
    document.addEventListener('visibilitychange', again);
    addEventListener('pageshow', again);
    setInterval(again, 6e4);
  };
  const save = async ({ filename, data: text, type = 'text/csv' }) => {
    const file = new File([text], filename, { type });
    if (matchMedia('(pointer: coarse)').matches && navigator.canShare && navigator.canShare({ files: [file] })) return navigator.share({ files: [file] });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(file);
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1e4);
  };
  return {
    colors: ['var(--series-1)', 'var(--series-2)'], data, start, save, redraw, reload: load,
    list: id => lists[id] || {},
    calc: (id, c) => { calcs[id] = c; },
    draw: (name, fn) => { if (fn) draws.push({ name, fn }); else draws.filter(d => d.name === name).forEach(run); },
    params: () => params,
    setParams: async p => { params = { ...params, ...p }; await loadList(params.snap); redraw(); },
    setLink: id => history.replaceState(null, '', '#' + id),
  };
})();

dash.calc('itunes_now',{inputs:['itunes_all'],fn:(history)=>{const m=new Map();history.forEach(r=>{const k=r.song+'|'+r.region;if(!m.has(k))m.set(k,[]);m.get(k).push(r);});const end=Math.max(...history.map(r=>+new Date(r.at)));const best=a=>{const v=a.map(r=>r.rank).filter(x=>x!=null);return v.length?Math.min(...v):null;};return [...m.values()].map(a=>{const l=a[a.length-1];return{song:l.song,region:l.region,current:l.rank,at:l.at,best7:best(a.filter(r=>+new Date(r.at)>=end-7*864e5)),best:best(a)};});}});
dash.calc('global_now',{inputs:['global_rank'],fn:(ranks)=>{const a=[...ranks].sort((x,y)=>new Date(x.at)-new Date(y.at));const l=a[a.length-1];const best=b=>{const v=b.map(r=>r.rank).filter(x=>x!=null);return v.length?Math.min(...v):null;};return[{current:l.rank,points:l.points,at:l.at,best7:best(a.filter(r=>+new Date(r.at)>=+new Date(l.at)-7*864e5)),best:best(a)}];}});
dash.calc('tme_now',{inputs:['tme_history'],fn:(history)=>{const m=new Map();history.forEach(r=>{const k=[r.platform,r.chart,r.song].join(' / ');if(!m.has(k))m.set(k,[]);m.get(k).push(r);});const end=Math.max(...history.map(r=>+new Date(r.at)));const best=a=>{const v=a.map(r=>r.rank).filter(x=>x!=null);return v.length?Math.min(...v):null;};return [...m].map(([id,a])=>{a.sort((x,y)=>new Date(x.at)-new Date(y.at));const l=a[a.length-1];return{id,platform:l.platform,chart:l.chart,song:l.song,current:l.rank,chart_date:l.chart_date,top:l.top,score:l.score,best7:best([...a.filter(r=>+new Date(r.at)>=end-7*864e5),l]),best:best(a)};});}});
dash.calc('rank_since',{inputs:['global_rank'],fn:(ranks)=>ranks.filter(r=>+new Date(r.at)>=Date.UTC(2026,11,22))});
dash.calc('rank_log',{inputs:['rank_since'],fn:(ranks)=>{const a=[...ranks].sort((x,y)=>new Date(x.at)-new Date(y.at));return a.map((r,i)=>({id:r.id,at:r.at,rank:r.rank,points:r.points,source:r.source,change:i?a[i-1].rank-r.rank:null})).reverse();}});
dash.calc('rank_stats',{inputs:['rank_since'],fn:(ranks)=>{const arr=v=>typeof v==='string'?JSON.parse(v):v||[];const a=[...ranks].sort((x,y)=>new Date(x.at)-new Date(y.at));const l=a[a.length-1];const day=a.filter(r=>new Date(r.at)>=+new Date(l.at)-864e5);const n=arr(dash.list(l.id).around).filter(x=>x.points>l.points).sort((x,y)=>y.pos-x.pos)[0];return[{current:l.rank,points:l.points,day_from:day[0].rank,best:Math.min(...a.map(r=>r.rank)),worst:Math.max(...a.map(r=>r.rank)),need:n?Math.round((n.points-l.points)*10)/10:null,next_pos:n?n.pos:null}];}});
dash.calc('rank_list',{inputs:['global_rank'],fn:(ranks)=>{const arr=v=>typeof v==='string'?JSON.parse(v):v||[];const a=ranks.filter(r=>r.list).sort((x,y)=>new Date(y.at)-new Date(x.at));const s=a.find(r=>r.id===dash.params().snap)||a[0];if(!s)return[];const f=k=>arr(dash.list(s.id)[k]).map(x=>({key:k+'-'+x.pos,list:k,pos:x.pos,artist:x.artist,points:x.points,at:s.at,gap:Math.round((x.points-s.points)*10)/10}));return[...f('around'),...f('top')];}});
// 新专辑《Shen》第一批六首歌，按专辑顺序；以后的新歌接着往后加：p 是 platforms.json 里的编号；first 是 Spotify 上线那天（UTC），at 是上线时间（UTC），海报用
const SONGS=[{name:'Enough',id:'enough',p:'spotify_track',first:'2026-12-21',at:'12/21 16:00',note:'12/21 那期前 200 名里还没有《Enough》。'},{name:'Edge of the Knife',id:'knife',p:'spotify_knife',first:'2026-12-26',at:'12/26 09:00',note:''},
 ...['Something','Headlights','Smile','Dumb'].map(name=>({name,id:name.toLowerCase(),p:'spotify_'+name.toLowerCase(),first:'2026-12-28',at:'12/28 16:00',note:''}))];
const ALBUM='SHEN',NEW=SONGS.map(s=>s.name),LATEST=[...SONGS.slice(2),SONGS[1],SONGS[0]],songOf=e=>e.dataset.song;
// 网页里每首歌重复的部分只写一份模板，在这里按歌展开；最新的歌在前
document.querySelectorAll('template[data-each]').forEach(t=>{t.outerHTML=(t.dataset.each==='album'?SONGS:LATEST).map(s=>t.innerHTML.replace(/\{\{(\w+)\}\}/g,(_,k)=>s[k])).join('');});
dash.calc('ww_now',{inputs:['ww_itunes'],fn:(chart)=>[...NEW,ALBUM].flatMap(song=>{const a=chart.filter(r=>r.song===song).sort((x,y)=>new Date(x.at)-new Date(y.at));const l=a[a.length-1];if(!l)return[];const best=b=>{const v=b.map(r=>r.rank).filter(x=>x!=null);return v.length?Math.min(...v):null;};return[{song,chart_date:l.chart_date,rank:l.rank,points:l.points,days:l.days,best7:best(a.filter(r=>+new Date(r.at)>=+new Date(l.at)-7*864e5)),best:best(a)}];})});
dash.calc('ww_near',{inputs:['ww_itunes'],fn:(chart)=>{const arr=v=>typeof v==='string'?JSON.parse(v):v||[];return [...NEW,ALBUM].flatMap(song=>{const s=chart.filter(r=>r.song===song).sort((x,y)=>new Date(y.at)-new Date(x.at)).find(r=>arr(r.around).length);return s?arr(s.around).map(x=>({song,pos:x.pos,title:x.title,points:x.points})):[];});}});
dash.calc('kpi',{inputs:['metric_history','records'],fn:(history,records)=>records.map(k=>{const a=history.filter(r=>r.series===k.series).sort((x,y)=>new Date(x.at)-new Date(y.at));const l=a[a.length-1];const w=a.filter(r=>+new Date(r.at)>=+new Date(l.at)-7*864e5).map(r=>r.value);return{series:k.series,current:l.value,at:l.at,high7:Math.max(...w),low7:Math.min(...w),best:Math.max(k.best??0,...a.map(r=>r.value)),note:'历史最高：'+k.note};})});
for(const{id}of SONGS)dash.calc(id+'_daily',{inputs:[id+'_streams'],fn:(plays)=>{const a=[...plays].sort((x,y)=>new Date(x.at)-new Date(y.at));return a.map((r,i)=>({id:r.id,at:r.at,day:r.day||new Date(+new Date(r.at)-42*36e5).toISOString().slice(0,10),streams:Number(r.streams),gain:i?r.streams-a[i-1].streams:Number(r.streams),source:r.source})).reverse();}});
dash.calc('song_now',{inputs:['spotify_top','song_history'],fn:(top,history)=>top.map(t=>{const a=history.filter(r=>r.song===t.song).sort((x,y)=>new Date(x.at)-new Date(y.at));const l=a[a.length-1];if(!l)return{position:t.position,song:t.song,streams:null,gain7:null,per_day:null};const T=+new Date(l.at);const ref=a.find(r=>{const d=(T-new Date(r.at))/864e5;return d>=6.5&&d<=8;});const o=a.find(r=>r.at.startsWith('2026-10-28'));return{position:t.position,song:t.song,streams:l.streams,gain7:ref?l.streams-ref.streams:null,per_day:o?Math.round((l.streams-o.streams)/((T-new Date(o.at))/864e5)):null};})});
const state=r=>el('span','zs-sub zs-old',r.failed_at?`${f(r.failed_at,NY)} 美东没抓到，先显示旧数据`:r.auto?'':'不自动更新');
const num=v=>v==null?'—':d3.format(',')(v);
const day=s=>/^\d{4}-\d\d-\d\d$/.test(s);
const f=(s,tz)=>{if(!s||isNaN(new Date(s)))return '—';const p={};new Intl.DateTimeFormat('en-US',{timeZone:tz,month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(new Date(s)).forEach(x=>p[x.type]=x.value);return `${p.month}/${p.day} ${p.hour}:${p.minute}`;};
const NY='America/New_York',BJ='Asia/Shanghai';
const stamp=s=>{if(!s)return '未注明';if(day(s)){const a=s.split('-');return `${+a[1]}/${+a[2]} 当天`;}return `${f(s,NY)} 美东 · ${f(s,BJ)} 北京`;};
const hrs=s=>(Date.now()-new Date(day(s)?s+'T23:59:00Z':s))/36e5;
const ago=s=>{if(!s)return '';const h=hrs(s);if(day(s)&&h<1)return '最新一期';return h<1?Math.max(1,Math.round(h*60))+' 分钟前':h<48?Math.round(h)+' 小时前':Math.round(h/24)+' 天前';};
const el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e;};
const link=(u,x)=>{if(!/^https:\/\//.test(u||''))return el('span','',x);const a=el('a','',x);a.href=u;a.target='_blank';a.rel='noopener';return a;};
const rows=(name,ds,cols,fill)=>dash.draw(name,tb=>{const g=dash.data(ds);tb.replaceChildren();if(g.status!=='ok'){const tr=el('tr');const td=el('td','',g.status==='error'?'这份数据没能读取':'—');td.colSpan=cols;tr.append(td);tb.append(tr);return;}fill(tb,g.data);});
const row=(tb,key,cells)=>{const tr=el('tr');tr.dataset.key=key;cells.forEach(([c,x])=>{const td=el('td',c);if(x instanceof Node)td.append(x);else if(Array.isArray(x))td.append(...x);else td.textContent=x;tr.append(td);});tb.append(tr);};

const none=(tb,n,x)=>{const tr=el('tr'),td=el('td','zs-off',x);td.colSpan=n;tr.append(td);tb.append(tr);};
const ok=id=>{const g=dash.data(id);return g.status==='ok'?g.data:null;};
const off=(v,t)=>v==null?el('span','zs-off',t||'未上榜'):num(v);
dash.draw('no1',e=>{const g=ok('itunes_now');e.textContent=g?g.filter(r=>r.song===songOf(e)&&r.current===1).length:'—';});
dash.draw('count',e=>{const g=ok('itunes_now');e.textContent=g?g.filter(r=>r.song===songOf(e)&&r.current!=null).length:'—';});
// 时间说明：统一写“最近更新”；Spotify 播放量另写统计到哪一天（UTC）
const upto=id=>{const s=SONGS.find(q=>q.p===id),a=s&&ok(s.id+'_daily');if(a)return a[0]&&a[0].day;
 if(id!=='spotify_artist')return null;const h=(ok('song_history')||[]).filter(r=>!NEW.includes(r.song)).map(r=>r.at).sort().pop();return h&&new Date(+new Date(h)-42*36e5).toISOString().slice(0,10);};
const when=r=>{const md=t=>t.split('-').slice(1).map(Number).join('/');if(day(r.as_of))return `最近更新 ${md(r.as_of)} 的榜单`;const u=upto(r.id);
 return (u?`播放量统计到 ${md(u)}（UTC）· `:'')+(SONGS.some(s=>s.p===r.id)&&!u?'还没公布播放量 · 最近查看 ':r.auto?'最近更新 ':'截至 ')+stamp(r.as_of);};
dash.draw('ts',e=>{const g=ok('platforms');const r=g&&g.find(x=>x.id===e.dataset.p);if(!r){e.textContent='—';return;}if(!r.as_of){e.textContent=`还没有数据（${f(r.captured,NY)} 美东查过）`;return;}e.replaceChildren(el('span',hrs(r.as_of)>r.max_age_hours?'zs-old':'',`${when(r)}（${ago(r.as_of)}）`),state(r));});
dash.draw('kv',e=>{const g=ok('kpi');const r=g&&g.find(x=>x.series===e.dataset.s);const v=r&&r[e.dataset.f];e.textContent=v==null?'—':typeof v==='number'?num(v):v;});
function spark(box,pts,o){
 box.replaceChildren();const W=box.clientWidth||150,HH=o.h,pad={l:6,r:6,t:20,b:32};
 if(!pts.length){box.append(el('span','zs-sub','还没有记录'));return;}
 const end=d3.max(pts,p=>p.t);const span=o.days===undefined?7:o.days;let start=span?Math.max(d3.min(pts,p=>p.t),end-span*864e5):d3.min(pts,p=>p.t);if(end-start<36e5)start=end-36e5;
 pts=pts.filter(p=>p.t>=start);const good=pts.filter(p=>p.v!=null);
 const x=d3.scaleLinear([start,end],[pad.l,W-pad.r]);let y;
 if(o.rank&&o.zoom&&good.length){const lo=d3.min(good,p=>p.v),hi=d3.max(good,p=>p.v),q=Math.max(5,(hi-lo)*.15);y=d3.scaleLinear([hi+q,Math.max(1,lo-q)],[HH-pad.b,pad.t]);}
 else if(o.rank){y=d3.scaleLinear([Math.max(10,(d3.max(good,p=>p.v)||10)*1.15),1],[HH-pad.b,pad.t]);}
 else{const a=[...good.map(p=>p.v),...(o.record!=null?[o.record]:[])];let lo=d3.min(a),hi=d3.max(a);if(lo===hi){lo*=.98;hi*=1.02;}y=d3.scaleLinear([lo-(hi-lo)*.15,hi],[HH-pad.b,pad.t]);}
 const s=d3.select(box).append('svg').attr('width',W).attr('height',HH).attr('role','img').attr('aria-label',`${o.name}：${good.length} 次记录，最新 ${good.length?num(good[good.length-1].v):'未上榜'}`);
 s.append('line').attr('x1',pad.l).attr('x2',W-pad.r).attr('y1',HH-18).attr('y2',HH-18).style('stroke','var(--cds-chart-axis)');
 if(o.record!=null){s.append('line').attr('x1',pad.l).attr('x2',W-pad.r).attr('y1',y(o.record)).attr('y2',y(o.record)).style('stroke','var(--cds-chart-reference)').style('stroke-dasharray','4 4');s.append('text').attr('class','zs-ax').attr('x',pad.l).attr('y',y(o.record)-5).text('历史最高 '+num(o.record));}
 s.append('path').attr('d',d3.line().defined(p=>p.v!=null).x(p=>x(p.t)).y(p=>y(p.v))(pts)).style('fill','none').style('stroke',dash.colors[0]).style('stroke-width',2);
 s.selectAll('circle').data(good).join('circle').attr('cx',p=>x(p.t)).attr('cy',p=>y(p.v)).attr('r',good.length>20?1.5:3).style('fill',dash.colors[0]);
 const used=[];if(o.record!=null)used.push([pad.l,y(o.record)-16,pad.l+130,y(o.record)]);
 const vals=good.map(p=>p.v),pick=[good[good.length-1],good[0],good[vals.indexOf(d3.min(vals))],good[vals.indexOf(d3.max(vals))],...[...good].reverse()];
 [...new Set(pick)].filter(Boolean).forEach(p=>{const tx=s.append('text').attr('class','zs-pt').text(num(p.v));const w=tx.node().getComputedTextLength()||String(num(p.v)).length*6;
  const x0=Math.max(0,Math.min(W-w,x(p.t)-w/2));const hit=[y(p.v)-6,y(p.v)+14].find(b=>b-9>=0&&b<=HH-19&&!used.some(u=>x0<u[2]+3&&x0+w>u[0]-3&&b-9<u[3]&&b+1>u[1]));
  if(hit==null){tx.remove();return;}used.push([x0,hit-9,x0+w,hit+1]);tx.attr('x',x0).attr('y',hit);});
 const lab=t=>{const q=f(new Date(t).toISOString(),NY);return end-start>2*864e5?q.split(' ')[0]:W<230?q.split(' ')[1]:q;};
 if(pts.length>1)s.append('text').attr('class','zs-ax').attr('x',pad.l).attr('y',HH-3).text(lab(start));
 s.append('text').attr('class','zs-ax').attr('x',W-pad.r).attr('y',HH-3).attr('text-anchor','end').text(lab(end));
 const tip=el('div','zs-tip');tip.hidden=true;box.append(tip);
 s.on('pointermove pointerdown',ev=>{if(!good.length)return;const mx=d3.pointer(ev)[0];const p=d3.least(good,q=>Math.abs(x(q.t)-mx));tip.hidden=false;tip.textContent=`${f(new Date(p.t).toISOString(),NY)}　${o.rank?'第 ':''}${num(p.v)}`;tip.style.left=Math.max(0,Math.min(W-tip.offsetWidth,x(p.t)-tip.offsetWidth/2))+'px';}).on('pointerleave',()=>{tip.hidden=true;});
}
dash.draw('gv',e=>{const g=ok('global_now');const v=g&&g[0]&&g[0][e.dataset.f];e.textContent=v==null?'—':num(v);});
dash.draw('gspark',e=>{const g=ok('rank_since');if(!g){e.textContent='—';return;}spark(e,g.map(q=>({t:+new Date(q.at),v:q.rank})).sort((a,b)=>a.t-b.t),{h:96,rank:true,zoom:true,name:'全球艺人榜名次'});});
dash.draw('kspark',e=>{const h=ok('metric_history'),r=ok('records');if(!h||!r){e.textContent='—';return;}const k=r.find(q=>q.series===e.dataset.s);const p=h.filter(q=>q.series===e.dataset.s).map(q=>({t:+new Date(q.at),v:q.value})).sort((a,b)=>a.t-b.t);const lo=d3.min(p,q=>q.v),hi=d3.max(p,q=>q.v),best=k&&k.best;const near=best!=null&&best-hi<=(hi-lo)*2;spark(e,p,{h:124,record:near?best:null,name:'走势'});});
dash.draw('tiles',box=>{const n=ok('itunes_now'),h=ok('itunes_all');box.replaceChildren();if(!n||!h){box.textContent='—';return;}
 const mine=n.filter(r=>r.song===songOf(box));if(!mine.length){box.append(el('span','zs-off','还没有在任何地区上榜，上榜后会自动出现。'));return;}
 const made=mine.sort((a,b)=>(a.current??999)-(b.current??999)).map(r=>{const m=(fld,c)=>{const v=el('span',c,r[fld]==null?'未上榜':r[fld]);return v;};
 const t=el('div','zs-tile');const sp=el('div','zs-spark');const dl=el('dl','zs-dl');const add=(a,fld)=>{const d=el('dd');d.append(m(fld,''));dl.append(el('dt','',a),d);};add('近 7 天最高','best7');add('历史最高','best');
 t.append(el('span','zs-lab',r.region),m('current','zs-rank'),sp,dl,el('span','zs-sub','更新 '+f(r.at,NY)));box.append(t);return[sp,r];});
 made.forEach(([sp,r])=>spark(sp,h.filter(q=>q.song===r.song&&q.region===r.region).map(q=>({t:+new Date(q.at),v:q.rank})).sort((a,b)=>a.t-b.t),{h:96,rank:true,name:r.region+' iTunes 名次'}));});
dash.draw('splink',e=>{const p=(ok('platforms')||[]).find(q=>q.id===e.dataset.p);if(p&&/^https:\/\/open\.spotify\.com\//.test(p.url))e.href=p.url;});
dash.draw('spsum',e=>{const g=ok('spotify_charts');if(!g){e.textContent='—';return;}const a=g.filter(r=>r.daily_rank!=null||r.weekly_rank!=null);e.textContent=a.length?'目前上榜：'+a.map(r=>r.region).join('、'):'目前没有歌曲上榜。';});
const withSong=(v,song,d)=>v==null?off(v):[el('b','',num(v)),el('span','zs-sub',[song,d].filter(Boolean).join(' · '))];
const md=s=>{const a=s.split('-');return `${+a[1]}/${+a[2]}`;};
rows('spc','spotify_charts',5,(tb,d)=>[...d].sort((a,b)=>(a.daily_rank??a.weekly_rank??999)-(b.daily_rank??b.weekly_rank??999)).forEach(r=>row(tb,r.region,[['zs-w',r.region],['',r.daily_rank==null?[off(null),el('span','zs-sub',md(r.daily_date)+' 榜单')]:withSong(r.daily_rank,r.daily_song,md(r.daily_date)+' 榜单')],['',r.weekly_rank==null?[off(null),el('span','zs-sub',md(r.weekly_date)+' 榜单')]:withSong(r.weekly_rank,r.weekly_song,md(r.weekly_date)+' 榜单')],['',off(r.best7_rank)],['',r.best_rank==null?off(null,'无记录'):withSong(r.best_rank,r.best_song,r.best_date&&r.best_date.replace(/-/g,'/'))]])));
const daily=e=>songOf(e)===ALBUM?albumDaily():ok(SONGS.find(s=>s.name===songOf(e)).id+'_daily');
// 已公布的歌都有数字的最新一天：晚公布的歌没补上之前，合计不往前走，免得少算
const lastDay=got=>got.filter(a=>a.length).map(a=>a[0].day).sort()[0];
// 专辑每天的合计：到那天为止每首歌最近一次的累计播放相加
const albumDaily=()=>{const got=SONGS.map(s=>ok(s.id+'_daily')||[]),last=lastDay(got);if(!last)return[];
 const days=[...new Set(got.flat().map(r=>r.day))].filter(d=>d<=last).sort(),sum=d=>d3.sum(got,a=>(a.find(r=>r.day<=d)||{streams:0}).streams);
 return days.map((day,i)=>({id:day,day,streams:sum(day),gain:sum(day)-(i?sum(days[i-1]):0),songs:got.filter(a=>a.some(r=>r.day<=day)).length})).reverse();};
dash.draw('es',e=>{const g=daily(e);const v=g&&g[0]&&g[0][e.dataset.f];e.textContent=v==null?'—':e.dataset.f==='day'?md(v):num(v);});
// 预览窗口：海报和放大的柱状图共用，先看再保存
const zoom={blob:null,file:''};
const preview=async({blob,file,alt,save,min=0})=>{const box=document.getElementById('zoom'),img=box.querySelector('img');zoom.blob=blob;zoom.file=file;document.getElementById('zoom-save').textContent=save;
 if(img.src)URL.revokeObjectURL(img.src);img.src=URL.createObjectURL(blob);img.alt=alt;img.style.minWidth=min+'px';
 if(!box.open)box.showModal();await img.decode().catch(()=>{});box.scrollTop=0;img.parentElement.scrollLeft=1e5;};
// 所有能下载的图片都带 RicePot 水印和这两行免责声明
const NOTICE=['数据仅供个人参考，并非官方发布','如果存在统计数据差异，请以官方数据为准'],SANS='-apple-system,"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif';
// 水印：斜着铺满整张；k 是缩放倍数
const watermark=(g,W,H,color,k=1)=>{g.save();g.beginPath();g.rect(0,0,W,H);g.clip();g.scale(k,k);g.rotate(-Math.PI/6);g.font=`500 34px ${SANS}`;g.textAlign='center';g.fillStyle=color;const w=W/k,h=H/k;
 for(let a=-Math.ceil(h/600)-1;a<w/300+1;a++)for(let b=-1;b<(h+w*.55)/300+1;b++){g.fillText('RicePot',a*300+75,b*300+80);g.fillText('RicePot',a*300+225,b*300+230);}g.restore();};
// 新高截图：原图下面加统计时间、截图时间和免责声明，再铺水印
async function shotPng(src,times){const i=await posterImg(src),k=i.naturalWidth/1000,W=i.naturalWidth,h=i.naturalHeight,lines=[...times,...NOTICE],H=Math.ceil(h+(32+36*lines.length)*k),c=el('canvas');c.width=W;c.height=H;const g=c.getContext('2d');
 g.fillStyle='#fff';g.fillRect(0,0,W,H);g.drawImage(i,0,0);g.fillStyle='#4d5c75';g.font=`400 ${24*k}px ${SANS}`;lines.forEach((t,j)=>g.fillText(t,28*k,h+(38+36*j)*k));watermark(g,W,H,'rgba(39,79,143,.13)',k);
 return new Promise((yes,no)=>c.toBlob(b=>b?yes(b):no(new Error('blob')),'image/png'));}
function chartPng(song,a){
 const n=a.length,W=Math.max(1000,n*136+100),H=1050,L=50,c=el('canvas');c.width=W;c.height=H;const g=c.getContext('2d'),F=SANS,last=a[n-1];
 const put=(t,x,y,px,{color='#1c2b45',weight=400,align='left',max=0}={})=>{g.font=`${weight} ${px}px ${F}`;const w=g.measureText(t).width;if(max&&w>max)g.font=`${weight} ${px*max/w}px ${F}`;g.fillStyle=color;g.textAlign=align;g.fillText(t,x,y);return x+w;};
 g.fillStyle='#fff';g.fillRect(0,0,W,H);
 put(song===ALBUM?`周深《Shen》专辑 Spotify 累计播放`:`周深《${song}》Spotify 累计播放`,L,84,40,{weight:600,max:W-2*L});
 put(num(last.streams),L,176,80,{weight:600,color:'#274f8f'});put(`${md(last.day)} 当天新增 +${num(last.gain)}`+(song===ALBUM&&last.songs<SONGS.length?`（第一批 ${SONGS.length} 首，已公布 ${last.songs} 首）`:''),L,232,30,{color:'#4d5c75'});
 [['#aec7e6','之前累计'],['#274f8f','当天新增']].forEach(([col,t],i)=>{g.fillStyle=col;g.fillRect(L+i*180,262,24,24);put(t,L+34+i*180,284,28,{color:'#4d5c75'});});
 const base=870,y=d3.scaleLinear([0,d3.max(a,q=>q.streams)||1],[0,470]),step=(W-2*L)/n,bw=Math.min(step*.76,150);
 a.forEach((q,i)=>{const mid=L+step*(i+.5),h=y(q.streams),k=y(q.gain);g.fillStyle='#aec7e6';g.fillRect(mid-bw/2,base-h,bw,h);g.fillStyle='#274f8f';g.fillRect(mid-bw/2,base-h,bw,k);
  put(num(q.streams),mid,base-h-46,30,{weight:600,align:'center',max:step-8});put('+'+num(q.gain),mid,base-h-13,27,{color:'#4d5c75',align:'center',max:step-8});put(md(q.day),mid,base+40,28,{color:'#4d5c75',align:'center'});});
 g.fillStyle='#8ea6c8';g.fillRect(L,base,W-2*L,2);put(`数据来源 Spotify · 统计截至 ${last.day.replace(/-/g,'/')}（UTC）`,L,960,25,{color:'#4d5c75'});NOTICE.forEach((t,i)=>put(t,L,996+i*32,22,{color:'#4d5c75'}));watermark(g,W,H,'rgba(39,79,143,.13)');
 return new Promise((yes,no)=>c.toBlob(b=>b?yes([b,W]):no(new Error('blob')),'image/png'));}
const openChart=async(song,a)=>{let made;try{made=await chartPng(song,a);}catch(e){return;}
 // 天数多时图可以左右滑动，字不会太小
 return preview({blob:made[0],file:`周深-${song}-播放量-${a[a.length-1].day}.png`,save:'保存图片',min:made[1]*.27,alt:`《${song}》Spotify 累计播放：`+a.map(q=>`${md(q.day)} 总数 ${num(q.streams)}，新增 ${num(q.gain)}`).join('；')});};
document.getElementById('zoom-save').addEventListener('click',e=>{if(zoom.blob)dash.save({filename:zoom.file,data:zoom.blob,type:'image/png'}).catch(x=>{if(x.name!=='AbortError')e.target.textContent='没存成，请长按图片保存';});});
document.getElementById('zoom-close').addEventListener('click',()=>document.getElementById('zoom').close());
document.getElementById('zoom').addEventListener('click',e=>{if(e.target===e.currentTarget)e.currentTarget.close();});
dash.draw('esc',box=>{const g=daily(box);box.replaceChildren();if(!g||!g.length){box.append(el('span','zs-sub','还没有播放量记录'));return;}
 const base='var(--plays-before)',add='var(--plays-new)';const key=el('div','zs-sub');[[base,'之前累计'],[add,'当天新增']].forEach(([c,x])=>{const i=el('span');i.style.cssText='display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;background:'+c;const w=el('span');w.style.marginRight='14px';w.append(i,document.createTextNode(x));key.append(w);});box.append(key);
 // 每根柱子都标数字：天数多了卡片变宽，还放不下就把字缩小一点，再放不下就左右滑动，先显示最近几天
 const a=[...g].reverse().slice(-30);box.closest('.zs-card').classList.toggle('zs-wide',a.length>5);
 const view=box.clientWidth||300,H=200,pen=document.createElement('canvas').getContext('2d'),wide=px=>{pen.font=`600 ${px}px ${getComputedStyle(box).fontFamily}`;return d3.max(a,q=>Math.max(pen.measureText(num(q.streams)).width,pen.measureText('+'+num(q.gain)).width))+3;};
 const size=wide(10)*a.length<=view?10:9,W=Math.max(view,Math.ceil(wide(size)*a.length)),roll=el('div','zs-roll'),inner=el('div');inner.style.cssText=`position:relative;width:${W}px`;roll.append(inner);box.append(roll);
 const x=d3.scaleBand(a.map(q=>q.id),[0,W]).padding(.25),y=d3.scaleLinear([0,d3.max(a,q=>q.streams)||1],[H-20,32]);const bw=Math.min(x.bandwidth(),64),mid=q=>x(q.id)+x.bandwidth()/2;
 const s=d3.select(inner).append('svg').attr('width',W).attr('height',H).attr('role','img').attr('aria-label',`《${songOf(box)}》Spotify 累计播放：`+a.map(q=>`${md(q.day)} 总数 ${num(q.streams)}，新增 ${num(q.gain)}`).join('；'));
 s.append('line').attr('x1',0).attr('x2',W).attr('y1',H-20).attr('y2',H-20).style('stroke','var(--cds-chart-axis)');
 const seg=(c,lo,hi)=>s.append('g').selectAll('rect').data(a).join('rect').attr('x',q=>mid(q)-bw/2).attr('width',bw).attr('y',q=>y(hi(q))).attr('height',q=>Math.max(0,y(lo(q))-y(hi(q)))).style('fill',c);
 seg(base,()=>0,q=>q.streams-q.gain);seg(add,q=>q.streams-q.gain,q=>q.streams);
 const lab=(c,yy,fn)=>s.append('g').selectAll('text').data(a).join('text').attr('class',c).attr('x',mid).attr('y',yy).attr('text-anchor','middle').text(fn);
 lab('zs-pt',q=>y(q.streams)-17,q=>num(q.streams)).style('font-weight',600).style('font-size',size+'px');lab('zs-pt',q=>y(q.streams)-5,q=>'+'+num(q.gain)).style('font-size',size+'px');lab('zs-ax',H-4,q=>md(q.day));
 if(W>view){roll.tabIndex=0;roll.scrollLeft=W;box.append(el('span','zs-sub','左右滑动看更早的日子'));}
 const big=el('button','zs-jump','放大 / 保存图片');big.type='button';big.onclick=()=>openChart(songOf(box),a);roll.onclick=big.onclick;roll.style.cursor='zoom-in';box.append(el('br'),big);
 const tip=el('div','zs-tip');tip.hidden=true;inner.append(tip);
 s.on('pointermove pointerdown',ev=>{const p=d3.least(a,q=>Math.abs(mid(q)-d3.pointer(ev)[0]));tip.hidden=false;tip.textContent=`${md(p.day)}　总数 ${num(p.streams)}　新增 ${num(p.gain)}`;tip.style.left=Math.max(0,Math.min(W-tip.offsetWidth,mid(p)-tip.offsetWidth/2))+'px';}).on('pointerleave',()=>{tip.hidden=true;});});
for(const{id}of SONGS)rows('sl_'+id,id+'_daily',4,(tb,d)=>d.length?d.forEach(r=>row(tb,r.id,[['zs-w',md(r.day)],['zs-n',num(r.gain)],['zs-n',num(r.streams)],['',r.source]])):none(tb,4,'还没有记录，Spotify 公布播放量后会自动出现'));
rows('songs','song_now',5,(tb,d)=>{const mx=d3.max(d,r=>r.streams);d.forEach(r=>{const b=el('span','zs-bar');b.style.width=(r.streams/mx*100)+'%';b.style.background=dash.colors[0];row(tb,r.song,[['zs-n',num(r.position)],['',[document.createTextNode(r.song),b]],['zs-n',num(r.streams)],['zs-n',r.gain7==null?off(null,'积累中'):'+'+num(r.gain7)],['zs-n',num(r.per_day)]]);});});
rows('others','itunes_now',5,(tb,d)=>d.filter(r=>!NEW.includes(r.song)&&r.song!==ALBUM).sort((a,b)=>(a.current??999)-(b.current??999)).forEach(r=>row(tb,encodeURIComponent(r.song)+','+encodeURIComponent(r.region),[['',r.song],['zs-w',[document.createTextNode(r.region),el('span','zs-sub',f(r.at,NY))]],['zs-n',off(r.current)],['zs-n',off(r.best7)],['zs-n',off(r.best)]])));
const och=(name,pf)=>rows(name,'other_charts',5,(tb,d)=>d.filter(r=>r.platform===pf).sort((a,b)=>(a.rank??999)-(b.rank??999)).forEach(r=>row(tb,r.id,[['zs-w',r.region],['',withSong(r.rank,r.song)],['zs-n',off(r.best7_rank,'—')],['zs-n',off(r.best_rank,'—')],['zs-w',f(r.as_of,NY)]])));
och('apl','Apple Music');och('shz','Shazam');
dash.draw('apsum',e=>{const g=ok('other_charts');if(!g){e.textContent='—';return;}const a=g.filter(r=>r.platform==='Apple Music'&&r.rank!=null);e.textContent=a.length?'目前上榜：'+a.map(r=>r.region).join('、'):'目前没有歌曲上榜，上榜后名次会显示在这里。';});
dash.draw('chips',box=>{const n=ok('itunes_now');box.replaceChildren();if(!n){box.textContent='—';return;}const mine=n.filter(r=>r.song===songOf(box));if(!mine.length)box.append(el('span','zs-off','还没有在任何地区上榜'));mine.sort((a,b)=>(a.current??999)-(b.current??999)).forEach(r=>{const c=el('span','zs-chip',r.region);const b=el('b','',r.current==null?'未上榜':r.current);c.append(b);box.append(c);});});
// iTunes 总览：照 kworb 总结页，每首歌一栏；最新的歌在最前，专辑在最后
const SUBS=Object.fromEntries(SONGS.map(s=>[s.name,'it-'+s.id])),isAlbum=t=>/^shen( - ep)?$/i.test(t);
const moved=c=>{if(!c)return null;if(c==='NE')return'新上榜';if(c==='RE')return'重新上榜';const n=parseInt(c,10);return n>0?'↑'+n:n<0?'↓'+(-n):null;};
dash.draw('sumline',e=>{const g=ok('itunes_page');if(!g){e.textContent='';return;}const n=g.filter(i=>!i.album).length;e.textContent=`现在有 ${n} 首歌${g.length>n?`、${g.length-n} 张专辑`:''}在榜。`;});
dash.draw('songcards',box=>{const g=ok('itunes_page');box.replaceChildren();if(!g){box.textContent='—';return;}
 const order=i=>i.album?(isAlbum(i.title)?-1:99):(LATEST.findIndex(s=>s.name===i.title)+1||50);
 [...g].sort((a,b)=>order(a)-order(b)).forEach(i=>{const c=el('div','zs-card zs-song'),h=el('h3','zs-h3');
  if(!i.album&&SUBS[i.title]){const b=el('button','zs-jump',i.title+' ›');b.type='button';b.onclick=()=>show(SUBS[i.title],true);h.append(b);}else h.textContent=i.title;
  c.append(h);if(i.album)c.append(el('span','zs-sub','专辑'));
  for(const s of new Set(i.rows.map(r=>r.service))){const rs=i.rows.filter(r=>r.service===s),n1=rs.filter(r=>r.rank===1&&!r.dupe).length;c.append(el('span','zs-lab',s+(n1?`（${n1} 个第 1）`:'')));const ul=el('ul');
   rs.forEach(r=>{const li=el('li',r.dupe?'zs-off':r.rank===1?'zs-one':''),m=moved(r.change);li.append(el('b','','#'+num(r.rank)),el('span','',r.region+(r.dupe?'（另一版本）':'')));if(m)li.append(el('span','zs-mv',m));ul.append(li);});c.append(ul);}
  box.append(c);});});
// 六首新歌在各平台的名次对照：只列目前至少有一首在榜的榜单，整个平台都没有时合成一行
dash.calc('new_songs',{inputs:['itunes_now','ww_now','spotify_charts','other_charts','tme_now'],fn:(it,ww,sp,oc,tm)=>{
 const out=[],add=(group,items)=>{const m=new Map();items.filter(i=>NEW.includes(i.song)&&(i.current!=null||i.best!=null)).forEach(i=>{if(!m.has(i.chart))m.set(i.chart,{});m.get(i.chart)[i.song]=i;});for(const[k,c]of m)if(!Object.values(c).some(i=>i.current!=null))m.delete(k);const low=r=>Math.min(...NEW.map(s=>r[1][s]?.current??999));if(!m.size)out.push({group,chart:'',cells:{}});[...m].sort((a,b)=>low(a)-low(b)).forEach(([chart,cells])=>out.push({group,chart,cells}));};
 const per=(rs,k)=>rs.flatMap(r=>Object.entries(r.songs||{}).map(([song,v])=>({song,chart:r.region,current:v[k],best:v.best})));
 add('iTunes 全球榜',ww.map(r=>({...r,chart:'',current:r.rank})));
 add('iTunes',it.map(r=>({...r,chart:r.region})));
 add('Spotify 日榜',per(sp,'daily'));add('Spotify 周榜',per(sp,'weekly'));
 add('Apple Music',per(oc.filter(r=>r.platform==='Apple Music'),'rank'));add('Shazam',per(oc.filter(r=>r.platform==='Shazam'),'rank'));
 for(const p of['由你榜','QQ音乐','酷狗音乐','酷我音乐'])add(p,tm.filter(r=>r.platform===p));
 return out;}});
rows('newsongs','new_songs',3,(tb,d)=>d.forEach(r=>row(tb,r.group+r.chart,[['',r.chart?[document.createTextNode(r.group),el('span','zs-sub',r.chart)]:r.group],...NEW.map(s=>{const c=r.cells[s];return['zs-n',!c||c.current==null?(c&&c.best!=null?[off(null),el('span','zs-sub','最高 '+num(c.best))]:off(null)):[el('b','',num(c.current)),el('span','zs-sub','最高 '+num(c.best))]];})])));
rows('vids','videos',3,(tb,d)=>d.forEach(r=>row(tb,r.title,[['',[link(r.url,r.title),el('span','zs-sub',r.channel)]],['zs-n',num(r.views)],['zs-w',f(r.as_of,NY)]])));
rows('plat','platforms',4,(tb,d)=>d.forEach(r=>{const old=!!r.as_of&&hrs(r.as_of)>r.max_age_hours;const a=el('span',old?'zs-old':'',r.as_of?when(r):'还没有数据');row(tb,r.id,[['',link(r.url,r.platform)],['zs-w',[a,el('span','zs-sub'+(old?' zs-old':''),ago(r.as_of)+(old?'，已过期':'')),state(r)]],['',r.result],['',r.basis]]);}));
const dmo=(name,pf)=>rows(name,'domestic',4,(tb,d)=>d.filter(r=>r.platform===pf).forEach(r=>row(tb,r.item,[['',r.item],['',r.result],['zs-w',r.as_of?f(r.as_of,BJ):'未注明'],['',link(r.url,r.source)]])));
dmo('dqq','QQ音乐');dmo('dkg','酷狗音乐');dmo('dun','由你榜');
const ofc=(name,pf)=>rows(name,'tme_now',6,(tb,d)=>{const a=d.filter(r=>r.platform===pf&&(r.current!=null||r.best7!=null)).sort((x,y)=>(x.current??999)-(y.current??999));if(!a.length)none(tb,6,'暂无数据');a.forEach(r=>row(tb,r.id,[['',r.chart],['',r.song],['zs-n',r.current!=null&&r.score!=null?[document.createTextNode(num(r.current)),el('span','zs-sub',r.score.toFixed(2)+' 分')]:off(r.current,r.top?`前 ${r.top} 名外`:null)],['zs-n',off(r.best7)],['zs-n',off(r.best)],['zs-w',md(r.chart_date)]]));});
ofc('oqq','QQ音乐');ofc('okg','酷狗音乐');ofc('okw','酷我音乐');
// 由你榜：每期一张表，本周实时在前，上周最终成绩在后；再早的期不在页面上列
dash.draw('unisongs',box=>{const g=ok('uni_songs');box.replaceChildren();if(!g){box.textContent='—';return;}
 const parts=['播放热度','畅销度','推荐度','传播度','喜好度'],order=LATEST.map(s=>s.name),all=order.flatMap(s=>(g[s]?.issues||[]).map(i=>({...i,song:s})));
 const issues=[...new Set(all.map(i=>i.issue))].sort().reverse().slice(0,2);if(!issues.length){box.append(el('p','zs-off','暂无数据'));return;}
 issues.forEach(n=>{const mine=all.filter(i=>i.issue===n),x=mine[0],d=t=>t.split('.').slice(1).map(Number).join('/');
  const h=el('h3','zs-h3',`第 ${+n.slice(4)} 期（${d(x.from)}–${d(x.to)}）· ${x.live?'实时':'最终成绩'}`);h.style.marginTop='16px';
  const w=el('div','zs-wrap'),t=el('table','zs-t'),th=el('thead'),tr=el('tr'),tb=el('tbody');['歌曲','名次','总分',...parts].forEach((c,i)=>tr.append(el('th',i?'zs-n':'',c)));th.append(tr);t.append(th,tb);w.append(t);
  mine.sort((a,b)=>a.rank-b.rank).forEach(i=>row(tb,n+i.song,[['zs-w',i.song],['zs-n',el('b','','第 '+num(i.rank))],['zs-n',i.score.toFixed(2)],...parts.map(p=>['zs-n',i.parts[p]==null?off(null,'—'):i.parts[p].toFixed(2)])]));
  box.append(h,w);});});
rows('uniother','tme_now',4,(tb,d)=>{const a=d.filter(r=>r.platform==='由你榜'&&!NEW.includes(r.song)&&(r.current!=null||r.best7!=null)).sort((x,y)=>(x.current??999)-(y.current??999));if(!a.length)none(tb,4,'暂无数据');a.forEach(r=>row(tb,r.id,[['',r.song],['zs-n',r.current!=null&&r.score!=null?[document.createTextNode(num(r.current)),el('span','zs-sub',r.score.toFixed(2)+' 分')]:off(r.current,`前 ${r.top} 名外`)],['zs-n',off(r.best7)],['zs-n',off(r.best)]]));});
dash.draw('favs',box=>{const g=ok('qq_favs');box.replaceChildren();if(!g||!g.length){box.textContent=g?'还没有数据':'—';return;}
 LATEST.map(s=>s.name).forEach(s=>{const a=g.filter(r=>r.song===s);if(!a.length)return;const l=a[a.length-1],c=el('div','zs-card');c.append(el('span','zs-lab',`《${s}》收藏`),el('span','zs-big',l.show));
  c.append(el('span','zs-sub',a.length>1?`${f(l.at,NY)} 美东从 ${a[a.length-2].show} 升到这里`:`看板从 ${f(l.at,NY)} 美东开始记录`));box.append(c);});});

dash.draw('rs',e=>{const g=ok('rank_stats');const v=g&&g[0]&&g[0][e.dataset.f];e.textContent=v==null?'—':num(v);});
dash.draw('wv',e=>{const g=ok('ww_now');const r=g&&g.find(q=>q.song===songOf(e));const v=r&&r[e.dataset.f];e.textContent=v==null?'—':num(v);});
dash.draw('wwts',e=>{const r=(ok('ww_now')||[]).find(q=>q.song===songOf(e));e.textContent=r?`最近更新 ${stamp(r.chart_date).replace(' 当天','')} 的榜单`:'—';});
dash.draw('wwline',e=>{const g=ok('ww_now'),r=g&&g.find(q=>q.song===songOf(e)),n=songOf(e)===ALBUM?'全球 iTunes 专辑榜':'全球 iTunes 单曲榜';e.textContent=!g?'—':r&&r.rank!=null?`${n}：第 ${num(r.rank)}（${num(r.points)} 分）`:`${n}：未上榜`;});
// 页首一句话：专辑和六首歌现在各有几个地区上榜
dash.draw('lead',e=>{const g=ok('itunes_now');if(!g){e.textContent='—';return;}const on=s=>g.filter(r=>r.song===s&&r.current!=null),say=a=>{const n=a.filter(r=>r.current===1).length;return `${a.length} 个地区上榜${n?`（${n} 个第 1）`:''}`;};
 const up=LATEST.map(s=>[s.name,on(s.name)]).filter(x=>x[1].length),al=on(ALBUM),wait=SONGS.length-up.length;
 e.textContent=`新专辑《Shen》第一批六首歌已上线。iTunes 专辑榜：${al.length?say(al):'还没有上榜'}。单曲榜：${up.map(([s,a])=>`《${s}》${say(a)}`).join('，')}${wait?`${up.length?'；':''}${up.length?'其余 '+wait+' 首':'六首歌'}还没有上榜`:''}。`;});
dash.draw('wwc',e=>{const g=ok('ww_itunes');if(!g){e.textContent='—';return;}spark(e,g.filter(q=>q.song===songOf(e)).map(q=>({t:+new Date(q.at),v:q.rank})).sort((a,b)=>a.t-b.t),{h:110,rank:true,zoom:true,name:'全球 iTunes 名次'});});
rows('wwn','ww_near',3,(tb,all)=>{const d=all.filter(r=>r.song===songOf(tb));if(!d.length)none(tb,3,'还没有进前 200 名');d.forEach(r=>{const mine=/^Zhou Shen - /.test(r.title);row(tb,String(r.pos),[['zs-n',num(r.pos)],['',mine?'周深 '+r.title:r.title],['zs-n',num(r.points)]]);if(mine)tb.lastElementChild.className='zs-me';});});
let range=1;
const rc=(name,k,o)=>dash.draw(name,e=>{const g=ok('rank_since');if(!g){e.textContent='—';return;}spark(e,g.map(q=>({t:+new Date(q.at),v:q[k]})).sort((a,b)=>a.t-b.t),{h:230,days:range,...o});});
rc('rkc','rank',{rank:true,zoom:true,name:'全球排名'});rc('ptc','points',{name:'积分'});
document.querySelectorAll('[data-range]').forEach(b=>b.addEventListener('click',()=>{range=+b.dataset.range;document.querySelectorAll('[data-range]').forEach(x=>x.setAttribute('aria-pressed',x===b?'true':'false'));dash.draw('rkc');dash.draw('ptc');}));
dash.draw('pick',sel=>{const g=ok('global_rank');sel.replaceChildren();if(!g)return;const seen=new Set();g.filter(r=>r.list).sort((a,b)=>new Date(b.at)-new Date(a.at)).filter((r,i)=>{const d=f(r.at,NY).split(' ')[0]+r.at.slice(0,4);const first=!seen.has(d);seen.add(d);return i<200||first;}).forEach((r,i)=>{const op=el('option','',f(r.at,NY)+' 美东'+(i?'':'（最新）'));op.value=i?r.id:'';sel.append(op);});sel.value=dash.params().snap||'';sel.onchange=()=>dash.setParams({snap:sel.value||null});});
// 新高截图。手机上“保存图片”会打开系统的分享菜单，电脑上直接下载
// 专辑《Shen》在各地 iTunes 专辑榜的历史最高名次：全部上过榜的地区，中英文地名都写
const CN={香港:'中国香港',澳门:'中国澳门',台湾:'中国台湾'},EN={香港:'Hong Kong',澳门:'Macau',台湾:'Taiwan',中国大陆:'Mainland China',马来西亚:'Malaysia',新加坡:'Singapore',越南:'Vietnam',泰国:'Thailand',印度尼西亚:'Indonesia',菲律宾:'Philippines',柬埔寨:'Cambodia',老挝:'Laos',文莱:'Brunei',蒙古:'Mongolia',日本:'Japan',韩国:'South Korea',印度:'India',澳大利亚:'Australia',新西兰:'New Zealand',加拿大:'Canada',美国:'United States',英国:'United Kingdom',爱尔兰:'Ireland',法国:'France',德国:'Germany',意大利:'Italy',西班牙:'Spain',葡萄牙:'Portugal',荷兰:'Netherlands',比利时:'Belgium',瑞士:'Switzerland',奥地利:'Austria',瑞典:'Sweden',挪威:'Norway',丹麦:'Denmark',芬兰:'Finland',波兰:'Poland',捷克:'Czechia',匈牙利:'Hungary',希腊:'Greece',土耳其:'Turkey',俄罗斯:'Russia',卢森堡:'Luxembourg',阿联酋:'UAE',沙特阿拉伯:'Saudi Arabia',以色列:'Israel',南非:'South Africa',巴西:'Brazil',墨西哥:'Mexico'};
const albumBest=()=>{const all=ok('itunes_albums')||[],order=Object.keys(EN),at=r=>{const i=order.indexOf(r);return i<0?999:i;};
 return{list:all.map(r=>({region:r.region,rank:Math.min(...r.points.map(p=>p[1]).filter(x=>x!=null))})).filter(r=>isFinite(r.rank)).sort((a,b)=>a.rank-b.rank||at(a.region)-at(b.region)),at:Math.max(0,...all.map(r=>r.at))*1000};};
function albumPng({list,at}){
 const W=1000,L=50,cols=3,cw=(W-2*L)/cols,rowH=100,n1=list.filter(r=>r.rank===1).length,top=226,box=Math.ceil(list.length/cols)*rowH+28,H=top+box+150,c=el('canvas');c.width=W;c.height=H;const g=c.getContext('2d');
 const put=(t,x,y,px,{color='#1c2b45',weight=400,max=0}={})=>{g.font=`${weight} ${px}px ${SANS}`;const w=g.measureText(t).width;if(max&&w>max)g.font=`${weight} ${px*max/w}px ${SANS}`;g.fillStyle=color;g.textAlign='left';g.fillText(t,x,y);return x+Math.min(w,max||w);};
 g.fillStyle='#fff';g.fillRect(0,0,W,H);put('周深专辑《Shen》iTunes 专辑榜历史最高',L-20,86,42,{weight:600,max:W-2*L+40});put('Zhou Shen · Album: SHEN - EP',L-20,132,26,{color:'#4d5c75'});
 put(`${list.length} 个国家和地区上榜`+(n1?`，${n1} 个第 1`:''),L-20,188,34,{weight:600,color:'#274f8f'});g.fillStyle='#fff3b0';g.fillRect(L-20,top,W-2*L+40,box);
 list.forEach((r,i)=>{const X=L+(i%cols)*cw,Y=top+14+Math.floor(i/cols)*rowH,n=Math.max(put('#'+r.rank,X,Y+44,34,{weight:700,color:'#a3161a'})+12,X+54);put(CN[r.region]||r.region,n,Y+43,32,{weight:600,max:X+cw-n-10});if(EN[r.region])put(EN[r.region],n,Y+76,23,{color:'#4d5c75',max:X+cw-n-10});});
 [`统计时间 ${stamp(new Date(at).toISOString())}`,'数据来源 iTunes（kworb）',...NOTICE].forEach((t,i)=>put(t,L-20,top+box+34+i*32,22,{color:'#4d5c75'}));watermark(g,W,H,'rgba(39,79,143,.13)');
 return new Promise((yes,no)=>c.toBlob(b=>b?yes(b):no(new Error('blob')),'image/png'));}
const made={key:'',blob:null,url:''};
const albumCard=()=>{const d=albumBest();if(!d.list.length)return null;const c=el('div','zs-card'),img=el('img'),b=el('button','zs-btn','预览 / 保存图片'),r=el('div','zs-row'),key=JSON.stringify(d),time=new Date(d.at).toISOString();
 img.alt='周深专辑《Shen》iTunes 专辑榜历史最高：'+d.list.map(q=>`${CN[q.region]||q.region} 第 ${q.rank}`).join('、');img.style.cursor='zoom-in';b.type='button';
 (async()=>{if(made.key!==key){const blob=await albumPng(d);if(made.url)URL.revokeObjectURL(made.url);Object.assign(made,{key,blob,url:URL.createObjectURL(blob)});}img.src=made.url;})().catch(()=>{img.hidden=true;});
 b.onclick=img.onclick=()=>{if(made.blob)preview({blob:made.blob,file:`周深-Shen-iTunes专辑榜-${time.slice(0,10)}.png`,save:'确认下载',alt:img.alt});};
 r.append(b);c.append(el('h3','zs-h3','专辑《Shen》iTunes 专辑榜历史最高'),el('span','zs-sub',`${d.list.length} 个国家和地区上榜，${d.list.filter(q=>q.rank===1).length} 个第 1`),el('span','zs-ts','统计时间 '+stamp(time)),img,r);return c;};
// 小图也是带水印和免责声明的版本，长按保存不会漏掉；看到时才生成，生成过的留着用
const marked=new Map(),markShot=(src,times)=>{if(!marked.has(src)){const p=shotPng(src,times).then(blob=>({blob,url:URL.createObjectURL(blob)}));p.catch(()=>marked.delete(src));marked.set(src,p);}return marked.get(src);};
const seenShot=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){seenShot.unobserve(e.target);e.target.load();}}),{rootMargin:'300px'});
dash.draw('shotlist',box=>{const g=ok('shots');box.replaceChildren();if(!g){box.textContent='—';return;}
 const first=albumCard();if(first)box.append(first);
 if(!g.length){box.append(el('p','zs-off','还没有新高，创新高后截图会自动出现在这里。'));return;}
 // 同一种榜只摆最高的那张，之前的收进下面的“归档”；都是最新的在前
 const best={},old=el('details','zs-archive'),grid=el('div','zs-shots');
 g.forEach(s=>{const b=best[s.key],d=b?(s.key.startsWith('no1|')?s.rank-b.rank:b.rank-s.rank):1;if(d>0||(d===0&&s.at>b.at))best[s.key]=s;});
 [...g].sort((a,b)=>b.at.localeCompare(a.at)).forEach(s=>{const no1=s.key.startsWith('no1|'),song=s.song===ALBUM?'Shen':s.song,src='data/shots/'+encodeURIComponent(s.file),name=no1?`《${song}》iTunes 专辑榜 ${s.rank} 个地区第 1`:s.chart+(song?`《${song}》`:'')+` 第 ${num(s.rank)}`;
  const times=[...(s.asof?['统计时间 '+(day(s.asof)?`${s.asof.replace(/-/g,'/')} 的榜单`:stamp(s.asof))]:[]),'截图时间 '+stamp(s.at)];
  const c=el('div','zs-card'),img=el('img'),b=el('button','zs-btn','保存图片'),r=el('div','zs-row');
  // 点图或按钮都先打开预览；保存的是加了水印和免责声明的版本
  img.load=()=>markShot(src,times).then(m=>{img.src=m.url;img.style.minHeight='';}).catch(()=>{});img.style.minHeight='160px';seenShot.observe(img);img.alt='kworb 截图：周深 '+name;img.style.cursor='zoom-in';b.type='button';b.textContent='预览 / 保存图片';
  b.onclick=img.onclick=async()=>{try{await preview({blob:(await markShot(src,times)).blob,file:s.file,save:'确认下载',alt:img.alt});}catch(x){b.textContent='图片没有打开，请刷新页面再试';}};
  r.append(b);
  // 前 100 名完整名单；补截的那种，时间和名次可能和新高那次不同，所以单独写
  if(s.full){const q=s.full,w=el('button','zs-btn','查看完整名单'),late=q.rank!==s.rank;w.type='button';w.onclick=async()=>{try{await preview({blob:await shotPng('data/shots/'+encodeURIComponent(q.file),['统计时间 '+stamp(q.asof||q.at),'截图时间 '+stamp(q.at)]),file:q.file,save:'确认下载',alt:`kworb 截图：全球艺人榜完整名单，周深第 ${q.rank}`});}catch(x){w.textContent='图片没有打开，请刷新页面再试';}};r.append(w);
   if(late)r.append(el('span','zs-ts',`完整名单是 ${stamp(q.asof||q.at)} 的榜，那时第 ${q.rank}`));}
  c.append(el('h3','zs-h3',name),el('span','zs-sub',no1?(s.prev==null?'整张专辑和六首歌在各地的名次':`之前最多 ${s.prev} 个地区第 1`):s.prev==null?'第一次上榜':`之前最高第 ${num(s.prev)}`),...times.map(t=>el('span','zs-ts',t)),img,r);(best[s.key]===s&&!(no1&&first)?box:grid).append(c);if(s.key==='global'&&best[s.key]===s)box.prepend(c);}); // 个人排名放最前，再到 iTunes
 if(grid.childElementCount){old.append(el('summary','',`归档：以前的新高和原始截图（${grid.childElementCount} 张）`),grid);box.append(old);}});
// 每日海报：用当前页面的数据在浏览器里画，宽 1500，高度跟着歌曲数量变。版式来自画布“SHEN 每日海报”，数字是画布上量的位置
const poster={key:null,blob:null,file:'',alt:''};
// 歌单来自最上面的 SONGS；4 首起自动换成两列歌单
const dayAdd=(day,n)=>new Date(+new Date(day)+n*864e5).toISOString().slice(0,10),dayGap=(a,b)=>Math.round((new Date(b)-new Date(a))/864e5);
const posterData=()=>{const got=SONGS.map(t=>ok(t.id+'_daily')||[]);if(got.every(a=>!a.length))return null;
 const last=lastDay(got);
 const top=ok('spotify_top')||[],hist=ok('popular')||{};
 const songs=SONGS.map((t,i)=>{const a=got[i].filter(r=>r.day<=last),rows=a.map((r,j)=>({day:r.day,streams:r.streams,
   gain:(a[j+1]?a[j+1].day===dayAdd(r.day,-1):r.day===t.first)?r.gain:null})); // 中间漏了一天就不算当日新增
  const h=hist[t.name],now=top.find(x=>x.song===t.name);
  return{name:t.name,first:t.first,at:t.at,rows,pop:h?{day:dayGap(t.first,h.first)+1,best:h.best,now:now?now.position:null}:null};});
 const live=songs.filter(s=>s.rows.length);if(!live.length)return null;
 return{last,songs,total:d3.sum(live,s=>s.rows[0].streams),gain:live.every(s=>s.rows[0].day===last&&s.rows[0].gain!=null)?d3.sum(live,s=>s.rows[0].gain):null};};
const posterImg=src=>new Promise((yes,no)=>{const i=new Image();i.onload=()=>yes(i);i.onerror=no;i.src=src;});
async function drawPoster(d){
 const cover=await posterImg('poster/cover.webp');
 const INK='#1c2b45',SUB='#4d5c75',OLD='#aec7e6',BLUE='#274f8f',DASH='#5f7dae',L=90,R=1410,X=774;
 const BIG='Didot,"Bodoni 72","Bodoni MT","Playfair Display",Georgia,"Songti SC",serif',NAME='Baskerville,"Libre Baskerville",Georgia,"Songti SC","Noto Serif SC",serif',SONG='"Songti SC","Noto Serif SC",serif',TXT='"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif';
 const n=d.songs.length,many=n>3,listRows=many?Math.ceil(n/2):n;
 const B=many?830+46.5*listRows:Math.max(730,725+46.5*(n-2)); // 顶部到这里结束
 // 每首歌的要点：有数据才写
 const items=d.songs.map(s=>{const now=s.rows[0],out=[];if(!now)return out;
  if(now.gain!=null)out.push([[`${md(now.day)} 当日新增 `],['+'+num(now.gain),1]]);
  if(s.pop){out.push([[`Day ${s.pop.day}`,1],[' 上榜周深个人 Popular 榜']]);
   out.push([...(s.pop.now?[['目前排名 '],[`Top ${s.pop.now}`,1],['，']]:[]),['最高排名 '],[`Top ${s.pop.best}`,1]]);}
  return out;});
 const heights=d.songs.map((s,i)=>s.rows.length?Math.max(372,291+41*items[i].length):110),T=B+100+d3.sum(heights),H=Math.ceil(T+390);
 const c=el('canvas');c.width=1500;c.height=H;const g=c.getContext('2d');
 const over=[],later=[]; // 封面、蓝底和文字最后画，水印不会压住它们
 // y 是文字中线；返回文字右边的位置，方便接着往后写
 const text=(t,x,y,size,font,{color=INK,align='left',max=0,weight=400,style=''}={})=>{const set=()=>{g.font=`${style} ${weight} ${size}px ${font}`;};set();let m=g.measureText(t);
  if(max&&m.width>max){size*=max/m.width;set();m=g.measureText(t);}
  const up=m.fontBoundingBoxAscent??size*.9,down=m.fontBoundingBoxDescent??size*.25,left=align==='left'?x:align==='right'?x-m.width:x-m.width/2,face=g.font;
  later.push(()=>{g.font=face;g.fillStyle=color;g.textAlign='left';g.fillText(t,left,y+(up-down)/2);});return left+m.width;};
 const rect=(x,y,w,h,col)=>{g.fillStyle=col;g.fillRect(x,y,w,h);};
 const dashed=(x,y,w,h)=>{g.strokeStyle=DASH;g.lineWidth=2;g.setLineDash([6,4]);g.strokeRect(x+1,y+1,w-2,h-2);g.setLineDash([]);};
 const bg=g.createLinearGradient(0,0,0,H);bg.addColorStop(0,'#d3deea');bg.addColorStop(.5,'#e4eaf4');bg.addColorStop(1,'#dbe4ef');rect(0,0,1500,H,bg);
 g.save();g.shadowColor='rgba(40,70,110,.28)';g.shadowBlur=60;g.shadowOffsetY=24;rect(L,90,640,640,'#cfdcea');g.restore();
 over.push(()=>g.drawImage(cover,L,90,640,640));
 // 右上：专辑和总播放
 const tagEnd=text(`${md(d.last)} 周深新专辑《Shen》Spotify 数据播报`,X+16,113.5,28,TXT,{color:'#fff',weight:600,max:R-X-32});over.push(()=>rect(X,90,tagEnd+16-X,48.6,BLUE));
 const big=many?170:142,q=big*.62,ty=many?237.4:223.4;text('《',X-4-q*.38,ty,q,SONG);const end=text('SHEN',X-4+q*.62,ty,big,BIG);text('》',end,ty,q,SONG);
 const who=text('周深 Zhou Shen',X,many?369.6:327.6,42,NAME);text('首张全英文大碟',who+24,many?372.1:330.1,30,TXT,{color:SUB});
 text('Spotify 专辑累计播放',X,many?492.8:389,30,TXT,{color:SUB});
 const gain=d.gain==null?'':'+'+num(d.gain);g.font=`600 36px ${TXT}`;const gw=gain?Math.max(g.measureText(gain).width,104)+22:0;
 const te=text(num(d.total),X,many?597:480.25,many?160:136,BIG,{color:BLUE,max:R-X-(many?0:gw)});
 if(gain&&many)text(gain,text('当日新增 ',X,710.6,32,TXT,{color:SUB}),710.6,32,TXT,{color:BLUE,weight:600});
 if(gain&&!many){text('当日新增',te+22,472,26,TXT,{color:SUB});text(gain,te+22,512,36,TXT,{color:BLUE,weight:600});}
 // 歌单
 const lx=many?L:X,ly=many?198.1:0;text('New Release',lx,591.65+ly,40,BIG);text('Spotify 上线时间 (UTC)',R,595.15+ly,26,TXT,{color:SUB,align:'right'});rect(lx,623.9+ly,R-lx,2,'#8ea6c8');
 d.songs.forEach((s,i)=>{const col=many&&i%2?780:lx,right=many&&!(i%2)?720:R,y=657.4+ly+46.5*(many?i>>1:i);
  text(String(i+1).padStart(2,'0'),col,y,32,BIG,{color:BLUE});text(`《${s.name}》`,col+36,y-.6,34,NAME,{max:right-col-200});text(s.at,right,y+1.2,26,TXT,{color:SUB,align:'right'});});
 // 小标题和图例
 text('单曲数据',text('Tracks',L,B+63.75,40,BIG)+16,B+66.5,28,TXT,{color:SUB});
 [['之前累计',992],['当日新增',1162],['待更新',1332]].forEach(([t,x],i)=>{if(i===2)dashed(x-34,B+54,22,22);else rect(x-34,B+54,22,22,i?BLUE:OLD);text(t,x,B+65.15,26,TXT,{color:SUB});});
 // 单曲：左边数据，右边 7 天图表，各首共用一个刻度
 const peak=d3.max(d.songs,s=>s.rows.length?s.rows[0].streams:0);let y=B+100;
 d.songs.forEach((s,i)=>{const h=heights[i],now=s.rows[0],top=now?31:29;rect(L,y,R-L,3,INK);
  const he=text(`\u00a0Track ${i+1}《${s.name}》`,L+4,y+top+26.2,36,NAME,{color:'#fff',max:460});const ty=y+top;over.push(()=>rect(L,ty,he+4-L,55.2,BLUE));
  if(!now){text('刚上线，等待 Spotify 公布播放量',R,y+56.3,28,TXT,{color:SUB,align:'right'});y+=h;return;}
  const age=dayGap(s.first,now.day)+1;
  text(`上线 ${age} 天累计播放`,L,y+122.7,28,TXT,{color:SUB});text(num(now.streams),L-4,y+199.8,108,BIG,{max:470});
  items[i].forEach((parts,j)=>{const cy=y+288+41.1*j;g.fillStyle=BLUE;g.beginPath();g.arc(L+5,cy+.5,5,0,7);g.fill();let x=L+22;parts.forEach(([t,hi])=>{x=text(t,x,cy,27,TXT,hi?{color:BLUE,weight:700}:{});});});
  // 最多 7 天：满 7 天后从 Day 2、Day 3 往后移
  const from=Math.max(1,age-6),base=y+h-98.4,lastH=now.streams/peak*164,wait=Math.min(Math.max(lastH+112,240),h-130),step=Math.min(24,(wait-lastH)/Math.max(1,7-age));
  for(let k=0;k<7;k++){const no=from+k,day=dayAdd(s.first,no-1),r=s.rows.find(z=>z.day===day),mid=624+k*122.33,x=mid-52,soon=no>age;
   text(`Day ${no}`,mid,base+27.65,26,TXT,{color:soon?SUB:INK,weight:600,align:'center'});text(md(day),mid,base+57.85,24,TXT,{color:SUB,align:'center'});
   if(soon){const bh=k===6?wait:lastH+step*(no-age);dashed(x,base-bh,104,bh);if(k===6)[...'敬请期待'].forEach((ch,m)=>text(ch,mid,base-bh/2+(m-1.5)*36-2,32,SONG,{color:BLUE,weight:700,align:'center'}));continue;}
   if(!r){rect(x,base-2,104,2,'#8ea6c8');text('未公布',mid,base-22,24,TXT,{color:SUB,align:'center'});continue;}
   const bh=r.streams/peak*164,gh=(r.gain||0)/peak*164;rect(x,base-bh,104,bh,OLD);rect(x,base-bh,104,gh,BLUE);
   text(num(r.streams),mid,base-bh-(r.gain==null?24:53),27,TXT,{weight:600,align:'center',max:104});if(r.gain!=null)text('+'+num(r.gain),mid,base-bh-22,24,TXT,{color:SUB,align:'center',max:104});}
  y+=h;});
 // 第一批六首已上线，专辑后面还有歌；放大到刚好占满一行
 rect(L,T,R-L,3,INK);g.font=`italic 600 93px ${NAME}`;const soon='FIRST 6 TRACKS OUT NOW';text(soon,L,T+94,93*Math.min(1.15,1316/g.measureText(soon).width),NAME,{color:BLUE,weight:600,style:'italic'});
 // 页脚：Spotify 每天美东 16:00 更新，换成 UTC 写
 const sl=t=>t.replace(/-/g,'/'),next=dayAdd(d.last,1),hour=new Intl.DateTimeFormat('en-US',{timeZone:NY,hour:'2-digit',hourCycle:'h23'}).format(new Date(next+'T21:00Z'))==='16'?21:20;
 ['数据来源 Spotify',`统计截至 ${sl(d.last)} (UTC)`,`更新时间 ${sl(next)} ${hour}:00 (UTC)`].forEach((t,i)=>text(t,L,T+224.5+39.2*i,26,TXT));
 NOTICE.forEach((t,i)=>text(t,R,T+264.65+36*i,24,TXT,{color:SUB,align:'right'}));
 // 水印：斜着铺满整张
 g.save();g.rotate(-Math.PI/6);g.font=`500 34px ${TXT}`;g.textAlign='center';g.fillStyle='rgba(255,255,255,.25)';
 for(let a=-Math.ceil(H/600)-1;a<6;a++)for(let b=-1;b<(H+800)/300;b++){g.fillText('RicePot',a*300+75,b*300+80);g.fillText('RicePot',a*300+225,b*300+230);}g.restore();
 [...over,...later].forEach(f=>f());
 return new Promise((yes,no)=>c.toBlob(b=>b?yes(b):no(new Error('blob')),'image/png'));}
dash.draw('poster',box=>{const d=posterData(),btn=box.querySelector('button'),say=box.querySelector('[role=status]');
 if(!d){btn.disabled=true;say.textContent='播放量还没读到，暂时不能生成海报';return;}
 const key=JSON.stringify(d);if(key===poster.key)return;poster.key=key;btn.disabled=true;say.textContent='正在生成海报…';
 drawPoster(d).then(b=>{if(poster.key!==key)return;poster.blob=b;poster.file=`周深-SHEN-${d.last}.png`;
  poster.alt=`海报：专辑累计播放 ${num(d.total)}；`+d.songs.filter(s=>s.rows.length).map(s=>`《${s.name}》累计 ${num(s.rows[0].streams)}`).join('；');btn.disabled=false;say.textContent=`海报统计到 ${md(d.last)}（UTC）`;
 }).catch(()=>{if(poster.key!==key)return;poster.key=null;say.textContent='海报没有生成，请刷新页面再试';});});
document.getElementById('poster-save').addEventListener('click',()=>{if(poster.blob)preview({blob:poster.blob,file:poster.file,alt:poster.alt,save:'确认下载'});});
const p1=v=>v==null?'—':d3.format(Number.isInteger(v)?',':',.1f')(v);
dash.draw('shotts',e=>{const g=ok('rank_list');e.textContent=g&&g[0]?'榜单时间 '+stamp(g[0].at):'—';});
// 前 10 名、周深和他前后各 5 名；中间断开的地方放 null
const rankRows=d=>{const top=d.filter(r=>r.list==='top'&&r.pos<=10),all=d.filter(r=>r.list==='around'),me=all.find(r=>r.artist==='Zhou Shen');const near=me?all.filter(r=>Math.abs(r.pos-me.pos)<=5&&!top.some(t=>t.pos===r.pos)):[];
 return[...top,...(near.length&&near[0].pos>11?[null]:[]),...near].map(r=>r&&{key:r.key,mine:r.artist==='Zhou Shen',cells:[num(r.pos),r.artist==='Zhou Shen'?'周深 Zhou Shen':r.artist,p1(r.points),r.artist==='Zhou Shen'?'—':(r.gap>0?'+':'')+p1(r.gap)]});};
rows('shot','rank_list',4,(tb,d)=>rankRows(d).forEach(r=>{if(!r){const tr=el('tr','zs-gap'),td=el('td','','⋯');td.colSpan=4;tr.append(td);tb.append(tr);return;}
 row(tb,r.key,r.cells.map((t,i)=>[i===1?'':'zs-n',t]));if(r.mine)tb.lastElementChild.className='zs-me';}));
function rankPng(d){const list=rankRows(d),W=1000,L=50,rowH=50,top=236,H=top+list.length*rowH+150,c=el('canvas');c.width=W;c.height=H;const g=c.getContext('2d'),cols=[[L+90,'right'],[L+125,'left'],[W-L-190,'right'],[W-L-14,'right']];
 const put=(t,x,y,px,{color='#1c2b45',weight=400,align='left',max=0}={})=>{g.font=`${weight} ${px}px ${SANS}`;const w=g.measureText(t).width;if(max&&w>max)g.font=`${weight} ${px*max/w}px ${SANS}`;g.fillStyle=color;g.textAlign=align;g.fillText(t,x,y);};
 g.fillStyle='#fff';g.fillRect(0,0,W,H);put('kworb 全球艺人榜',L,84,42,{weight:600});const me=list.find(r=>r&&r.mine);if(me)put(`周深 第 ${me.cells[0]}，${me.cells[2]} 分`,L,142,34,{weight:600,color:'#274f8f'});
 ['名次','艺人','分数','比周深'].forEach((t,i)=>put(t,cols[i][0],top-22,25,{align:cols[i][1],color:'#4d5c75'}));
 list.forEach((r,n)=>{const y=top+n*rowH;g.fillStyle='#d5deeb';g.fillRect(L,y,W-2*L,1);if(!r){put('⋯',W/2,y+33,28,{align:'center',color:'#4d5c75'});return;}
  if(r.mine){g.fillStyle='#1c2b45';g.fillRect(L,y,W-2*L,rowH);}r.cells.forEach((t,i)=>put(t,cols[i][0],y+35,28,{align:cols[i][1],color:r.mine?'#fff':'#1c2b45',weight:r.mine?600:400,max:i===1?460:0}));});
 [`统计时间 ${stamp(d[0].at)}`,'数据来源 kworb.net',...NOTICE].forEach((t,i)=>put(t,L,top+list.length*rowH+38+i*32,22,{color:'#4d5c75'}));watermark(g,W,H,'rgba(39,79,143,.13)');
 return new Promise((yes,no)=>c.toBlob(b=>b?yes(b):no(new Error('blob')),'image/png'));}
document.getElementById('rank-save').addEventListener('click',async()=>{const d=ok('rank_list');if(!d||!d.length)return;const me=d.find(r=>r.artist==='Zhou Shen');
 await preview({blob:await rankPng(d),file:`周深-全球艺人榜-第${me?me.pos:''}名-${d[0].at.slice(0,16).replace(/[-:]/g,'')}.png`,save:'确认下载',alt:`kworb 全球艺人榜，周深第 ${me?me.pos:'—'}，${stamp(d[0].at)}`});});
rows('rlog','rank_log',5,(tb,d)=>d.slice(0,200).forEach(r=>row(tb,r.id,[['zs-w',f(r.at,NY)],['zs-n',num(r.rank)],['zs-n',r.change==null?'—':r.change>0?'↑ '+r.change:r.change<0?'↓ '+(-r.change):'持平'],['zs-n',p1(r.points)],['',r.source]])));
dash.draw('rlogn',e=>{const n=(ok('rank_log')||[]).length;e.textContent=n>200?`这里显示最近 200 次，全部 ${n} 次在“导出全部排名记录”里。`:'';});
dash.draw('checked',e=>{const m=ok('meta');e.textContent=m&&m.checked?`最近一次自动检查：${stamp(m.checked)}`:'';});
const cell=v=>{let t=v==null?'':String(v);if(typeof v==='string'&&/^[=+\-@\t]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
document.querySelectorAll('[data-export]').forEach(b=>b.addEventListener('click',async()=>{let good=true;try{const li=b.dataset.export==='list';const d=ok(li?'rank_list':'rank_log')||[];const head=li?['名单','名次','艺人','分数','比周深']:['时间（美东）','排名','比上一次','分数','来源'];const body=d.map(r=>li?[r.list==='top'?'前20名':'周深前后',r.pos,r.artist,r.points,r.gap]:[f(r.at,NY),r.rank,r.change,r.points,r.source]);await dash.save({filename:li?'global_rank_list.csv':'zhou_shen_rank_history.csv',data:'\ufeff'+[head,...body].map(x=>x.map(cell).join(',')).join('\r\n')});}catch(x){good=!!(x&&x.name==='AbortError');}document.querySelectorAll('#export-fail').forEach(p=>{p.hidden=good;});}));
const tabEls=()=>[...document.querySelectorAll('.zs-tab')],panes=()=>[...document.querySelectorAll('.zs-pane')];
const subEls=()=>[...document.querySelectorAll('.zs-subtab')],subPanes=()=>[...document.querySelectorAll('.zs-subpane')];
const show=(id,save)=>{const link=id;if(subPanes().some(p=>p.id===id)){subPanes().forEach(p=>{p.hidden=p.id!==id;});subEls().forEach(t=>{const on=t.dataset.sub===id;t.setAttribute('aria-selected',on?'true':'false');t.tabIndex=on?0:-1;});id='itunes';}if(!panes().some(p=>p.id===id))return;panes().forEach(p=>{p.hidden=p.id!==id;});tabEls().forEach(t=>{const on=t.dataset.tab===id;t.setAttribute('aria-selected',on?'true':'false');t.tabIndex=on?0:-1;if(on){const b=t.parentElement;if(b.scrollWidth>b.clientWidth)b.scrollLeft=t.offsetLeft-b.offsetLeft-(b.clientWidth-t.offsetWidth)/2;}});if(save){dash.setLink(link);dash.redraw();}};
for(const[els,key]of[[tabEls,'tab'],[subEls,'sub']])els().forEach(t=>{t.addEventListener('click',()=>show(t.dataset[key],true));t.addEventListener('keydown',e=>{const a=els(),i=a.indexOf(t),n=e.key==='ArrowRight'?i+1:e.key==='ArrowLeft'?i-1:null;if(n==null)return;e.preventDefault();const x=a[(n+a.length)%a.length];x.focus();show(x.dataset[key],true);});});
if(location.hash)show(decodeURIComponent(location.hash.slice(1)),false);
let before=null,subBefore=null;
window.addEventListener('beforeprint',()=>{if(before==null){const p=panes().find(q=>!q.hidden);before=p?p.id:'';const q=subPanes().find(x=>!x.hidden);subBefore=q&&q.id;}subPanes().forEach(p=>{p.hidden=false;});panes().forEach(p=>{p.hidden=false;});});
window.addEventListener('afterprint',()=>{if(before!=null){const b=before;before=null;if(subBefore)show(subBefore,false);if(b)show(b,false);}});

// 手机通知：通知码要登记到 GitHub 之后才会真的收到
const PUSH_KEY='BEb43te8Es7c9n3Nn1f6_PJ08r4X7AdS73ztOyFrNEANutAnXYhupPmZlk6ECAIzEPRGdii8yvgbxDnClUYa32s';
(async()=>{const say=x=>{document.getElementById('push-state').textContent=x;},on=document.getElementById('push-on'),copy=document.getElementById('push-copy');
 const ios=/iPhone|iPad/.test(navigator.userAgent);
 navigator.serviceWorker?.addEventListener('message',e=>{if(e.data==='highs'){show('highs',true);dash.reload();}});
 if(!('serviceWorker'in navigator&&'PushManager'in window&&'Notification'in window)){on.hidden=true;say(ios?'请从手机桌面的“周深数据”图标打开，再来这里开启通知（需要 iOS 16.4 或更新的系统）。':'这个浏览器不支持通知，请用手机桌面上的图标打开。');return;}
 let code='';const ready=s=>{code=s.endpoint;on.hidden=true;copy.hidden=false;say('这台手机已允许通知。第一次开启时，还要点“复制通知码”，发给 Claude 登记，之后才会收到。');};
 copy.onclick=async()=>{try{await navigator.clipboard.writeText(code);copy.textContent='已复制';}catch(x){say('没能自动复制，请长按选中下面这段：'+code);}};
 on.onclick=async()=>{on.disabled=true;try{if(await Notification.requestPermission()!=='granted'){say('手机没有允许通知。请到手机的“设置 → 通知 → 周深数据”里打开，再回来点一次。');return;}
  const reg=await navigator.serviceWorker.ready;const key=Uint8Array.from(atob(PUSH_KEY.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));
  ready(await reg.pushManager.getSubscription()||await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key}));}catch(x){console.error(x);say('没有开启成功，请关掉重开网页再试一次。');}finally{on.disabled=false;}};
 try{const reg=await navigator.serviceWorker.register('sw.js');const s=await reg.pushManager.getSubscription();if(s&&Notification.permission==='granted')ready(s);}catch(x){console.error(x);}
})();

dash.start();
