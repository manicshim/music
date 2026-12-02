(async () => {
  "use strict";

  const sleep = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));
  const parser = new DOMParser();
  const currentUrl = new URL(location.href);
  const memberKey = currentUrl.searchParams.get("memberKey");
  const listUrl = new URL("/mymusic/artistfan/mymusicartistfan_listPaging.htm", location.origin);
  const artists = new Map();

  if (location.hostname !== "www.melon.com") {
    throw new Error("www.melon.com의 팬맺은 아티스트 페이지에서 실행하세요.");
  }
  if (!memberKey) throw new Error("현재 팬 목록 URL에서 memberKey를 찾지 못했습니다.");

  function collectArtists(html) {
    const documentFromResponse = parser.parseFromString(html, "text/html");

    for (const element of documentFromResponse.querySelectorAll("*")) {
      const source = [
        element.getAttribute("href"),
        element.getAttribute("onclick"),
        element.getAttribute("data-artist-id"),
        element.getAttribute("data-artistId"),
      ].filter(Boolean).join(" ");
      const match = source.match(/artistId[^0-9]+([0-9]+)/i)
        || source.match(/goArtistDetail\(['\"]?([0-9]+)/i);

      if (!match) continue;
      const artistId = match[1];
      const name = element.getAttribute("title") || element.textContent.trim() || null;
      if (!artists.has(artistId)) artists.set(artistId, { artist_id: artistId, list_name: name });
    }
  }

  let previousCount = -1;
  for (let startIndex = 1; startIndex <= 1000; startIndex += 20) {
    const pageUrl = new URL(listUrl);
    pageUrl.searchParams.set("startIndex", String(startIndex));
    pageUrl.searchParams.set("pageSize", "20");
    pageUrl.searchParams.set("memberKey", memberKey);
    pageUrl.searchParams.set("orderBy", "UPDT_DATE");
    const response = await fetch(pageUrl, {
      credentials: "include",
      headers: { "X-Requested-With": "XMLHttpRequest" },
    });
    if (!response.ok) throw new Error(`팬 목록 조회 실패: HTTP ${response.status}`);
    collectArtists(await response.text());
    if (artists.size === previousCount) break;
    previousCount = artists.size;
    await sleep(250);
  }

  if (!artists.size) throw new Error("팬 아티스트 ID를 찾지 못했습니다.");

  const results = [];
  let completed = 0;
  for (const artist of artists.values()) {
    const sourceUrl = `/artist/intimacy.htm?artistId=${encodeURIComponent(artist.artist_id)}`;
    const response = await fetch(sourceUrl, { credentials: "include" });
    if (!response.ok) {
      results.push({ ...artist, source_url: new URL(sourceUrl, location.origin).href, error: `HTTP ${response.status}` });
      continue;
    }

    const documentFromResponse = parser.parseFromString(await response.text(), "text/html");
    const sns = documentFromResponse.querySelector("#afrFacebook, #afrTwitter");
    const temperatureText = sns?.dataset.userTemper
      || documentFromResponse.querySelector(".himself_layer .txt em")?.textContent.trim();
    const fanMoment = [...documentFromResponse.querySelectorAll(".moment li")]
      .find((node) => node.textContent.includes("팬이 된 날"));
    const fanYear = fanMoment?.querySelector(".year")?.textContent.trim();
    const fanMonthDay = fanMoment?.querySelector(".month_day")?.textContent.trim();

    results.push({
      artist_id: artist.artist_id,
      artist_name: sns?.dataset.artistName
        || documentFromResponse.querySelector(".friendship_tit .tit")?.textContent.trim()
        || artist.list_name,
      temperature: temperatureText == null ? null : Number(temperatureText),
      temperature_as_of: documentFromResponse.querySelector(".stus_txt .date")?.textContent.trim() || null,
      fan_rank: sns?.dataset.userRank == null ? null : Number(sns.dataset.userRank),
      ranked_fan_count: sns?.dataset.totalUserRank == null ? null : Number(sns.dataset.totalUserRank),
      fan_since: fanYear && fanMonthDay ? `${fanYear}.${fanMonthDay.replace("/", ".")}` : null,
      source_url: new URL(sourceUrl, location.origin).href,
    });
    completed += 1;
    console.log(`친밀도 수집 ${completed}/${artists.size}: ${results.at(-1).artist_name}`);
    await sleep(250);
  }

  const payload = {
    collected_at: new Date().toISOString(),
    timezone: "Asia/Seoul",
    source: "Melon authenticated web",
    fan_artist_count: results.length,
    artists: results,
  };
  const blob = new Blob([`${JSON.stringify(payload, null, 2)}\n`], { type: "application/json" });
  const download = document.createElement("a");
  download.href = URL.createObjectURL(blob);
  download.download = `melon-fans-${new Date().toISOString().slice(0, 10)}.json`;
  download.click();
  URL.revokeObjectURL(download.href);
  console.log(`완료: ${results.length}명. 다운로드 파일: ${download.download}`);
})();
