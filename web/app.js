const labels={liked_songs:['좋아요 수집','곡'],fan_artists:['팬 아티스트','명'],playlists:['내 플레이리스트','개'],playlist_tracks:['플레이리스트 수록곡','곡'],recent_items:['최근곡 수집','곡'],listening_events:['청취 이벤트','건']};
const esc=v=>String(v??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
const dateOnly=v=>/^\d{8}$/.test(v||'')?`${v.slice(0,4)}-${v.slice(4,6)}-${v.slice(6,8)}`:'미제공';
const renderTracks=(items,kind)=>items.length?items.map(t=>`<div class="track"><span>${kind==='recent'?'최근 '+t.position:kind==='most'||kind==='annual'?t.position+'위':t.position}</span><div><strong>${esc(t.title)}</strong><p>${esc(t.artists.join(', '))} · ${esc(t.album)}</p><p>발매 ${esc(dateOnly(t.issue_date))}${t.genres?.length?' · '+esc(t.genres.join(', ')):''} · Song ID ${esc(t.song_id)}${kind==='annual'?` · ${t.months_appeared}개월 등장 · 최고 ${t.best_rank}위`:''}</p></div><small>${kind==='recent'?'최신순 위치':kind==='annual'?'파생 순위':kind==='most'?'Melon 순위':'Melon 원본'}</small></div>`).join(''):'<p class="empty-copy">이 범위에서 제공된 곡이 없습니다.</p>';

document.querySelectorAll('.tabs a').forEach(link=>link.addEventListener('click',()=>{document.querySelectorAll('.tabs a').forEach(item=>item.classList.remove('active'));link.classList.add('active')}));

fetch('/api/dashboard').then(r=>{if(!r.ok)throw Error(r.status);return r.json()}).then(data=>{
 const live=data.mode==='live', tracks=data.tracks||{};
 document.querySelector('#mode-badge').textContent=live?'LIVE SNAPSHOT':'DEMO DATA';
 document.querySelector('#mode-badge').classList.toggle('live',live);
 document.querySelector('#notice').textContent=data.notice;
 document.querySelector('#dashboard').innerHTML=Object.entries(data.summary).map(([k,v])=>`<article class="stat"><p>${labels[k][0]}</p><strong>${v===null?'—':Number(v).toLocaleString('ko-KR')}</strong><small>${esc(data.summary_meta?.[k]||(v===null?'원본 데이터 미제공':labels[k][1]+' · 수집 스냅샷'))}</small></article>`).join('');

 const artists=data.artists||[], affinity=data.affinity_reference;
 document.querySelector('#artists').innerHTML=artists.length?artists.map(a=>`<div class="artist"><div class="avatar">♪</div><div><strong>${esc(a.name)}${a.is_fan?' · 팬':''}</strong><p>좋아요 곡 ${a.liked_tracks}개${a.fan_since?` · 팬 시작 ${esc(a.fan_since)}`:''}${a.fan_count==null?'':` · 공개 팬 ${Number(a.fan_count).toLocaleString('ko-KR')}명`}${a.temperature_source?` · 온도 기준 ${esc(a.temperature_as_of)}`:''}</p></div><div class="degree">${a.fan_temperature==null?'—':a.fan_temperature+'°'}</div></div>`).join(''):'<p class="empty-copy">수집된 아티스트가 없습니다.</p>';
 document.querySelector('#affinity-status').innerHTML=affinity?`<div class="affinity-reference"><strong>${esc(affinity.artist)} · 팬 친밀도 온도 ${esc(affinity.display)}</strong><p>${esc(affinity.source)} · ${esc(affinity.as_of)} KST</p><p>친밀도는 Melon 원본 온도(°) 단위입니다.</p></div>`:'<p>팬 아티스트·친밀도 데이터가 아직 수집되지 않았습니다.</p>';

 document.querySelector('#recent-tracks').innerHTML=renderTracks(tracks.recent||[],'recent');
 document.querySelector('#recent-basis').textContent=data.recent_scope?`${data.recent_scope.as_of} KST 조회 기준 · 최신 항목 우선 · 개별 재생일/시각 미제공`:'조회 기준 미제공';

 const rankingSets={one:{items:tracks.most_listened_1m||[],meta:data.ranking_periods?.['1m'],kind:'most'},three:{items:tracks.most_listened_3m||[],meta:data.ranking_periods?.['3m'],kind:'most'},year:{items:tracks.most_listened_1y_derived||[],meta:data.ranking_periods?.['1y'],kind:'annual'}};
 const showRanking=key=>{const set=rankingSets[key];document.querySelector('#most-tracks').innerHTML=renderTracks(set.items,set.kind);const coverage=set.meta?.coverage_months?.length?` · 데이터 제공 월 ${set.meta.coverage_months.join(', ')}`:'';document.querySelector('#ranking-period').textContent=set.meta?`${set.meta.period_start} ~ ${set.meta.period_end} KST · ${set.meta.ranking_as_of} 수집 · ${set.meta.method}${coverage}`:'기간 정보 미제공';document.querySelectorAll('[data-ranking]').forEach(button=>button.classList.toggle('active',button.dataset.ranking===key));};
 document.querySelectorAll('[data-ranking]').forEach(button=>button.addEventListener('click',()=>showRanking(button.dataset.ranking)));
 showRanking('one');

 const monthly=data.monthly_rankings||[], maxMonthly=Math.max(1,...monthly.map(m=>m.ranked_item_count));
 document.querySelector('#monthly-chart').innerHTML=monthly.map(m=>`<div class="month-bar"><span>${esc(m.label)}</span><div><i style="width:${m.ranked_item_count/maxMonthly*100}%"></i></div><strong>${m.ranked_item_count}</strong></div>`).join('')+'<p class="scope">수치는 월별 청취 횟수가 아니라 MCP가 제공한 월별 순위 항목 수입니다.</p>';

 let likedPage=1; const pageSize=50;
 const renderLiked=()=>{const query=document.querySelector('#liked-search').value.trim().toLowerCase();const filtered=(tracks.liked||[]).filter(t=>!query||[t.title,t.album,...t.artists].join(' ').toLowerCase().includes(query));const pages=Math.max(1,Math.ceil(filtered.length/pageSize));likedPage=Math.min(likedPage,pages);document.querySelector('#liked-tracks').innerHTML=renderTracks(filtered.slice((likedPage-1)*pageSize,likedPage*pageSize),'liked');document.querySelector('#liked-page-status').textContent=`${filtered.length.toLocaleString('ko-KR')}곡 · ${likedPage}/${pages} 페이지`;document.querySelector('#liked-prev').disabled=likedPage===1;document.querySelector('#liked-next').disabled=likedPage===pages;};
 document.querySelector('#liked-search').addEventListener('input',()=>{likedPage=1;renderLiked()});document.querySelector('#liked-prev').addEventListener('click',()=>{likedPage--;renderLiked()});document.querySelector('#liked-next').addEventListener('click',()=>{likedPage++;renderLiked()});renderLiked();

 document.querySelector('#playlists').innerHTML=(data.playlists||[]).map(p=>`<details class="playlist"><summary><strong>${esc(p.name)}</strong><span>${Number(p.available_track_count||0).toLocaleString('ko-KR')}곡 수집 / Melon 표시 ${Number(p.song_count||0).toLocaleString('ko-KR')}곡</span><small>수정 ${esc(p.updated_at||'날짜 미제공')} KST</small></summary><div class="playlist-tracks">${renderTracks(p.tracks||[],'playlist')}</div></details>`).join('');
 document.querySelector('#connection').textContent=live?'연결됨':'데모 모드';document.querySelector('#connection').className=live?'connected':'waiting';document.querySelector('#last-sync').textContent=(data.collected_at||data.as_of||'수집 전')+(live?' KST':'');
}).catch(()=>{document.querySelector('#notice').textContent='아카이브 API에 연결할 수 없습니다.'});
