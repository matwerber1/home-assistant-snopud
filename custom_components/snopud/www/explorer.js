// Native Home Assistant custom panel. No external resources or stored session data.
const esc = s => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;')
  .replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const fmt = (n,k) => n == null ? '—' : (n/(k==='wh'?1000:100)).toLocaleString('en-US',
  k==='wh'?{maximumFractionDigits:3}:{style:'currency',currency:'USD'});
const shift = (d,n) => new Date(Date.parse(d)+86400000*n).toISOString().slice(0,10);
const option = (value,text) => `<option value="${esc(value)}">${esc(text)}</option>`;
const range = p => p.start+' – '+p.end;
const columns = {time:'Period start · PT',wh:'Energy (kWh)',cents:'Cost (USD)',count:'Recorded',
  missing:'Missing',estimated:'Estimated',negative:'Negative'};
const sumText = (r,k) => ['wh','cents'].includes(k)?fmt(r[k],k):r[k];
const fields = Object.keys(columns);
const markup = `
<link rel="stylesheet" href="/snopud-assets/style.css">
<header><ha-menu-button></ha-menu-button><strong>SnoPUD Explorer</strong>
<button id="refresh">Refresh</button></header>
<main>
<form><section class="controls">
<label>Account<select id="entry"></select></label>
<label>View<select id="source"><option value="">Account total</option></select></label>
<label>From<input required type="date" id="start"></label>
<label>Through<input required type="date" id="end"></label>
<label>Group by<select id="unit"><option value="interval">15 minutes</option>
<option value="hour">Hour</option><option selected value="day">Day</option>
<option value="month">Month</option></select></label>
<button class="primary">Apply</button></section>
<div class="row"><span>Pacific time</span><button type="button" data-days="1">Yesterday</button>
<button type="button" data-days="7">7 days</button><button type="button" data-days="30">30 days</button>
<label><input type="checkbox" id="compare"> Compare previous period</label></div></form>
<p id="message" role="status">Opening archive…</p>
<div id="result" hidden>
<section class="identity"><div class="row"><b id="account"></b><button id="reveal">Show IDs</button></div>
<div id="meters"></div></section>
<div id="cards"></div>
<section><div class="row"><h2>Usage over time</h2><select aria-label="Chart metric" id="metric">
<option value="wh">Energy · kWh</option><option value="cents">Cost · USD</option></select></div>
<div id="legend"></div><div class="scroll" tabindex="0" id="chart"></div>
<small id="hint">Hover over a bar for details.</small></section>
<section><div class="row"><h2>Readings</h2>
<select id="filter" aria-label="Filter readings"><option value="">All readings</option>
<option value="missing">Missing</option><option value="estimated">Estimated</option>
<option value="negative">Negative</option></select><button id="csv">Export CSV</button></div>
<div class="scroll"><table><thead></thead><tbody></tbody></table></div>
<div class="row"><span id="page"></span><button id="prev">Previous</button><button id="next">Next</button></div>
</section><p>Missing counts empty 15-minute slots, including reporting delays and time outside a meter’s observed dates.
Totals include available readings only. A dash means no data or incomplete pricing.
Negative counts intervals with negative usage or cost. Individual meters may include channels excluded from account totals.</p>
</div></main>`;

class Explorer extends HTMLElement {
  constructor(){
    super();
    this.attachShadow({mode:'open'}).innerHTML=markup;
    this.q=s=>this.shadowRoot.querySelector(s);
    this.el=id=>this.q('#'+id);
    this.order='time'; this.sign=1; this.seq=0;
    this.bind();
    this.observer=new ResizeObserver(()=>{if(this.data)this.chart()});
  }
  connectedCallback(){this.observer.observe(this)}
  disconnectedCallback(){
    this.observer.disconnect();
    if(this.show){this.show=false;this.clear('Refresh to open the archive.');this.el('source').replaceChildren();this.ha=null}
  }
  set hass(value){
    const changed=this.ha?.connection!==value.connection;
    this.ha=value;
    this.q('ha-menu-button').hass=value;
    if(changed) this.init();
  }
  set narrow(value){this.q('ha-menu-button').narrow=value}
  bind(){
    const e=this.el;
    this.q('form').onsubmit=event=>{event.preventDefault();this.load()};
    e('refresh').onclick=()=>this.init();
    this.shadowRoot.querySelectorAll('[data-days]').forEach(b=>b.onclick=()=>{
      e('end').value=shift(this.today,-1);
      e('start').value=shift(this.today,-Number(b.dataset.days));
      this.load();
    });
    e('entry').onchange=()=>{this.show=false;e('source').value='';this.load()};
    for(const k of ['source','compare','unit'])e(k).onchange=()=>this.load();
    for(const k of ['start','end'])e(k).oninput=()=>this.clear('Apply to update the report.');
    e('reveal').onclick=()=>{this.show=!this.show;this.load()};
    e('metric').onchange=()=>this.chart();
    e('filter').onchange=()=>{this.index=0;this.table()};
    e('prev').onclick=()=>{this.index--;this.table()};
    e('next').onclick=()=>{this.index++;this.table()};
    e('csv').onclick=()=>this.csv();
    this.q('thead').onclick=event=>{
      const k=event.target.dataset.sort;
      if(!k)return;
      this.sign=k===this.order?-this.sign:1;this.order=k;this.index=0;this.table();
    };
  }
  clear(msg){
    this.seq++; this.data=null;
    this.el('message').textContent=msg; this.el('result').hidden=true;
    for(const k of ['meters','account','chart','cards'])this.el(k).replaceChildren();
    this.q('tbody').replaceChildren();
    return this.seq;
  }
  async init(){
    const e=this.el,token=this.clear('Opening archive…');
    this.show=false;
    const prior=e('entry').value || new URLSearchParams(location.search).get('entry');
    e('entry').replaceChildren(); e('source').innerHTML=option('','Account total');
    try{
      const {entries,today}=await this.ha.callWS({type:'snopud/explore'});
      if(token!==this.seq)return;
      if(!entries.length)return this.clear('No accounts available. Enable Explorer under SnoPUD → Configure.');
      this.today=today;
      e('entry').innerHTML=entries.map(a=>option(a.id,a.name+' · '+a.account)).join('');
      if(entries.some(a=>a.id===prior))e('entry').value=prior;
      if(!e('start').value)e('start').value=shift(today,-30);
      if(!e('end').value)e('end').value=shift(today,-1);
      await this.load();
    }catch{if(token===this.seq)this.clear('Cannot open archive. Check admin access and refresh.')}
  }
  async load(){
    const e=this.el,token=this.clear('Reading local archive…');
    const args=Object.fromEntries(['entry','source','start','end','unit'].map(k=>[k,e(k).value]));
    e('source').innerHTML=option('','Account total');
    if(!args.entry||!args.start||!args.end||args.start>args.end||shift(args.start,365)<args.end)
      return this.clear('Choose an account and a range of 1–366 days.');
    try{
      const data=await this.ha.callWS({type:'snopud/explore',...args,compare:e('compare').checked,reveal:!!this.show});
      if(token!==this.seq)return;
      this.data=data;this.index=0;
      e('account').textContent='Account '+data.account;
      e('reveal').textContent=this.show?'Hide IDs':'Show IDs';
      const newest=data.meters[0]?.last;
      data.meters.forEach((m,i)=>{
        const name='Meter '+m.label+' · '+(i+1);
        if(m.id)e('source').add(new Option(name,m.id));
        const line=document.createElement('div');
        line.textContent=name+' · '+m.role+(m.first?' · '+m.first.slice(0,10)+' → '+m.last.slice(0,10):'')+
          (m.last && m.last===newest?' · Latest observed':'');
        e('meters').append(line);
      });
      if(!data.meters.length)e('meters').textContent='No meter readings archived yet.';
      if(this.show)e('meters').append('Unavailable historical IDs stay masked.');
      e('source').value=args.source;
      e('message').textContent=data.current.total.count?'':'No readings for this period.';
      this.cards();e('result').hidden=false;this.chart();this.table();
    }catch{if(token===this.seq)this.clear('Could not load this report. Check the dates and refresh accounts.')}
  }
  cards(){
    const {current,previous}=this.data;
    this.el('cards').innerHTML=['wh','cents','count','missing'].map(k=>{
      const a=current.total,b=previous?.total;
      return `<article>${columns[k]}<strong>${sumText(a,k)}</strong>
        <small>${b?'Previous '+sumText(b,k):k==='count'?a.estimated+' estimated':k==='missing'?'15-minute slots':''}</small></article>`;
    }).join('');
  }
  chart(){
    const e=this.el,k=e('metric').value,{current,previous}=this.data;
    const sets=previous?[current,previous]:[current];
    e('legend').innerHTML=sets.map(p=>'<span>'+range(p)+'</span>').join('');
    const n=Math.max(...sets.map(p=>p.rows.length));
    const y=v=>160*(high-v)/span;
    let marks='';
    const stride=Math.max(1,Math.ceil(n/720));
    const groups=Math.ceil(n/stride);
    const available=Math.max(250,e('chart').clientWidth-83);
    const dx=Math.max(12,Math.min(170,available/groups));
    let max=0;
    const bars=sets.map(({rows})=>Array.from({length:groups},(_,j)=>{
      const part=rows.slice(j*stride,(j+1)*stride);
      if(!part.length)return null;
      const value=part.some(r=>r[k]!=null)?part.reduce((t,r)=>t+(r[k]??0),0):null;
      max=Math.max(max,Math.abs(value||0));
      return {value,label:part[0].time+(part.length>1?' → '+part.at(-1).time:'')};
    }));
    const neg=bars.some(a=>a.some(b=>b?.value<0)),base=neg?88:166,scale=(neg?78:154)/(max||1);
    for(let i=0;i<groups;i++){
      const x=68+i*dx,w=dx*.84/sets.length;
      bars.forEach((series,j)=>{
        const b=series[i];if(!b)return;
        const h=Math.abs(b.value||0)*scale;
        marks+=`<rect data-i="${i}" data-j="${j}" x="${x+j*w}" y="${base-(b.value>=0?h:0)}" width="${Math.max(1,w-1)}" height="${Math.max(h,2)}" class="s${j}${b.value==null?' gap':''}"><title>${esc(b.label)} · ${fmt(b.value,k)}</title></rect>`;
      });
      if(i%Math.ceil(114/dx)===0)marks+=`<text x="${x}" y="188">${esc(bars[0][i]?.label.slice(0,16).replace('T',' ')||'')}</text>`;
    }
    const grid=(neg?[1,0,-1]:[1,.5,0]).map(f=>{
      const y=base-max*f*scale;
      return `<text x="61" y="${y+4}" text-anchor="end">${fmt(f*max,k)}</text>
        <path d="M68 ${y}h${groups*dx}" stroke="currentColor" opacity=".15"/>`;
    });
    e('chart').innerHTML=`<svg width="${Math.ceil(groups*dx+82)}" height="202" role="img" aria-label="${columns[k]} by period">${max?grid.join(""):""}${marks}</svg>`;
    e('hint').textContent=(stride>1?'Bars sum available values in groups of '+stride+'. ':'')+'Hover or tap a bar for details. Orange marks missing values.';
    e('chart').onpointerover=event=>{
      const {i}=event.target.dataset;
      if(i!=null)e('hint').textContent=bars.map(a=>a[i]).filter(Boolean).map(b=>b.label+' · '+fmt(b.value,k)).join('  /  ');
    };
  }
  table(){
    const e=this.el,f=e('filter').value,k=this.order;
    this.rows=this.data.current.rows.filter(r=>!f||r[f]).sort((a,b)=>
      a[k]===b[k]?0:a[k]==null?1:b[k]==null?-1:this.sign*(a[k]>b[k]?1:-1));
    const start=this.index*50,n=this.rows.length;
    this.q('thead').innerHTML='<tr>'+fields.map(c=>`<th><button data-sort="${c}">${columns[c]}${k===c?(this.sign>0?' ↑':' ↓'):''}</button></th>`).join('')+'</tr>';
    this.q('tbody').innerHTML=this.rows.slice(start,start+50).map(r=>'<tr>'+fields.map(c=>{
      const warn=c==='missing'&&r[c]||c==='estimated'&&r[c],neg=c==='negative'&&r[c]||c!=='time'&&r[c]<0;
      return `<td class="${neg?'neg':warn?'warn':''}">${esc(sumText(r,c))}</td>`;
    }).join('')+'</tr>').join('');
    e('page').textContent=n?`${start+1}–${Math.min(start+50,n)} of ${n}`:'No matching rows';
    e('prev').disabled=!start;e('next').disabled=start+50>=n;e('csv').disabled=!n;
  }
  csv(){
    const rows=this.rows.map(r=>fields.map(k=>r[k]==null?'':k==='wh'?r.wh/1000:k==='cents'?r.cents/100:r[k]).join(','));
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([[Object.values(columns).join(','),...rows].join('\r\n')],{type:'text/csv'}));
    a.download='snopud-'+this.data.current.start+'-'+this.el('unit').value+'.csv';
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }
}
if(!customElements.get('snopud-explorer'))customElements.define('snopud-explorer',Explorer);
