/* Statistical values and rankings come from Python. JS renders and plots them. */
(() => {
    "use strict";
    const root = document.getElementById("music-charts");
    if (!root) return;
    const $ = id => document.getElementById(id);
    const format = value => Number(value).toLocaleString(undefined, { maximumFractionDigits: 1 });
    const colors = ["#1a8000", "#000080", "#a63710", "#742b8e", "#8b5b00"];
    const dashPatterns = ["", "8 3", "2 3", "10 3 2 3", "5 5"];
    const selected = { albums: new Set(), artists: new Set(), genres: new Set(), decades: new Set() };
    const listSorts = { albums: "listens", artists: "listens", genres: "listens", decades: "year" };
    const catalogs = {};
    let stats;
    let activeBoard = null;

    function element(tag, text, className) {
        const node = document.createElement(tag);
        if (text !== undefined) node.textContent = text;
        if (className) node.className = className;
        return node;
    }

    function share(row, metric) {
        return row[metric === "seconds" ? "time_share" : "listen_share"];
    }

    function amount(row, metric) {
        return metric === "seconds" ? `${format(row.minutes)} min` : `${format(row.listens)} plays`;
    }

    function card(label, value, detail, ranking, numeric = true) {
        const node = element("div", undefined, `stat-card ${numeric ? "lcd-counterbox-parent" : "lcd-listbox lcd-box"}`);
        const display = element("div", undefined, numeric ? "lcd-counterbox-display" : "lcd-listbox-display");
        display.append(element("p", String(value).toUpperCase(), `${numeric ? "lcd-counterbox-counter" : "lcd-listbox-element"} lcd-panel lcd-flicker-text`));
        node.append(display, element("h3", label.toUpperCase()));
        if (detail) node.append(element("small", detail));
        node.setAttribute("role", "button");
        node.setAttribute("aria-label", `${label}: ${value}. View ranking`);
        node.tabIndex = 0;
        const openRanking = () => {
            activeBoard = null;
            for (const button of $("record-buttons").children) button.setAttribute("aria-pressed", "false");
            showBoard(ranking);
        };
        node.addEventListener("click", openRanking);
        node.addEventListener("keydown", event => {
            if (event.key === "Enter" || event.key === " ") { event.preventDefault(); openRanking(); }
        });
        return node;
    }

    function tableFor(board) {
        const table = element("table");
        const head = element("thead");
        const heading = element("tr");
        for (const column of board.columns) { const th = element("th", column.label); th.scope = "col"; heading.append(th); }
        head.append(heading);
        const body = element("tbody");
        for (const row of board.rows) {
            const tr = element("tr");
            for (const column of board.columns) {
                const value = row[column.key];
                const output = value === null || value === undefined ? "—" : column.format === "text" || column.format === "year" ? String(value) : format(value) + (column.format === "percent" ? "%" : "");
                tr.append(element("td", output));
            }
            body.append(tr);
        }
        if (!board.rows.length) { const tr = element("tr"), td = element("td", "No qualifying entries in the available reports."); td.colSpan = board.columns.length; tr.append(td); body.append(tr); }
        table.append(head, body);
        return table;
    }

    function showBoard(board, scroll = true) {
        if (!board) return;
        $("ranking-title").textContent = board.title;
        $("ranking-description").textContent = board.description;
        $("ranking-table").replaceChildren(tableFor(board));
        $("ranking-view").hidden = false;
        if (scroll) $("ranking-view").scrollIntoView({ block: "nearest" });
    }

    function basicBoard(period, category, metric) {
        const chronological = category === "decades";
        return { title: `${period.label} · ${category}`, description: chronological ? "Decades in chronological order." : `Ranked by ${metric === "seconds" ? "listening time" : "album plays"}.`,
            columns: [...(chronological ? [] : [{key:"rank",label:"Rank",format:"number"}]),{key:"label",label:category === "albums" ? "Album" : "Name",format:"text"},{key:"listens",label:"Plays",format:"number"},{key:"minutes",label:"Minutes",format:"number"},{key:"share",label:"Share",format:"percent"}],
            rows: period.rankings[category][chronological ? "chronological" : metric].map(row => ({...row,label:row.artist ? `${row.artist} — ${row.name}` : row.name,share:share(row,metric)})) };
    }

    function currentHistory() { return stats.history.by_metric[$("ranking-metric").value]; }

    function renderInsights(period) {
        const history = currentHistory();
        const month = history.by_month[period.id];
        $("monthly-analysis").hidden = !month;
        $("monthly-metrics").replaceChildren();
        if (month) {
            $("monthly-analysis-note").textContent = `${period.label}. “New” means first observed in available logs. Missing prior reports leave turnover and retention unavailable.`;
            for (const stat of month.metrics) {
                const button = element("button", undefined, "navbutton outsideborder monthly-stat");
                button.type = "button";
                const value = stat.value === null ? "—" : stat.unit === "year" ? String(stat.value) : `${format(stat.value)}${stat.unit}`;
                button.append(element("span", stat.label), element("strong", value), element("small", stat.description));
                button.addEventListener("click", () => { activeBoard = {kind:"monthly",key:stat.id}; showBoard(month.boards[stat.id]); });
                $("monthly-metrics").append(button);
            }
        }
        const names = [["comebacks","Comeback of the month"],["one_hit","One-hit wonders"],["domination","Chart domination"],["perennials","Perennial favourites"],["longevity","Chart longevity"],["number_ones","Most months at No. 1"],["chart_runs","Longest chart run"],["no1_runs","Longest No. 1 run"],["top10","Most Top 10 appearances"],["resurrections","Resurrection chart"]];
        $("record-buttons").replaceChildren(...names.map(([key,label]) => {
            const button = element("button", label, "navbutton outsideborder");
            button.type = "button";
            button.setAttribute("aria-pressed", String(activeBoard?.kind === "record" && activeBoard.key === key));
            button.addEventListener("click", () => { activeBoard = {kind:"record",key}; renderInsights(period); showBoard(month && ["comebacks","resurrections"].includes(key) ? month.boards[key] : history.boards[key]); });
            return button;
        }));
        const coverage = stats.history.coverage;
        $("record-coverage").firstElementChild.textContent = `${coverage.months} monthly reports${coverage.start ? ` · ${coverage.start} to ${coverage.end}` : ""}. ${stats.history.definitions.note}${coverage.missing.length ? ` Missing: ${coverage.missing.join(", ")}.` : ""}`;
        const board = activeBoard?.kind === "monthly" ? month?.boards[activeBoard.key] : activeBoard?.kind === "record" ? (month && ["comebacks","resurrections"].includes(activeBoard.key) ? month.boards[activeBoard.key] : history.boards[activeBoard.key]) : null;
        if (board) showBoard(board, false);
        else $("ranking-view").hidden = true;
    }

    function historyTable(data) {
        const rows = [5,10,25].map(limit => {
            const h = data[String(limit)];
            return {threshold:`Top ${limit}`,streak:`${h.streak}${h.streak_is_minimum ? "+" : ""}`,latest:h.latest?.month || "Never observed",ago:h.latest?.months_ago,previous:h.previous?.month || "Never observed",previousAgo:h.previous?.months_ago};
        });
        const wrapper = element("div", undefined, "album-history-details");
        const highlights = element("div", undefined, "history-highlights");
        const first = element("div", undefined, "history-highlight");
        first.append(element("strong", "First appearance"), element("span", data.first_appearance || "—"));
        const best = element("div", undefined, "history-highlight");
        const peak = data.max_monthly_listens == null ? "—" : `${format(data.max_monthly_listens)} plays · ${data.max_listens_month}`;
        best.append(element("strong", "Most listens in a month"), element("span", peak));
        highlights.append(first, best);
        wrapper.append(element("p", "History through the selected month. + marks a minimum confirmed streak where earlier reports are unavailable. Previous appearance excludes the selected month."), highlights, tableFor({rows, columns:[{key:"threshold",label:"Chart",format:"text"},{key:"streak",label:"Current streak",format:"text"},{key:"latest",label:"Latest appearance",format:"text"},{key:"ago",label:"Months ago",format:"number"},{key:"previous",label:"Previous appearance",format:"text"},{key:"previousAgo",label:"Months ago",format:"number"}]}));
        return wrapper;
    }

    function renderShares(target, rows, metric) {
        const fragment = document.createDocumentFragment();
        for (const row of rows) {
            const item = element("div", undefined, "share-row");
            item.dataset.unknown = String(row.name === "Unknown");
            const label = element("div", undefined, "share-label");
            label.append(element("span", row.name), element("strong", `${format(share(row, metric))}%`));
            const bar = element("div", undefined, "share-bar");
            bar.setAttribute("aria-hidden", "true");
            const fill = element("span", undefined, "share-fill");
            fill.style.width = `${share(row, metric)}%`;
            bar.append(fill);
            item.title = `${row.name}: ${amount(row, metric)}`;
            item.append(label, bar);
            fragment.append(item);
        }
        target.replaceChildren(fragment);
        if (!rows.length) target.append(element("p", "No listening recorded for this period.", "chart-note"));
    }

    function renderPeriod() {
        const period = stats.periods.find(p => p.id === $("period-select").value);
        const metric = $("ranking-metric").value;
        const s = period.summary;
        const coverage = period.kind === "year" || period.kind === "all"
            ? `${period.kind === "all" ? "All-time compilation" : "Annual compilation"} · ${new Date(period.start + "T00:00:00").toLocaleDateString()} – ${new Date(period.end + "T00:00:00").toLocaleDateString()}` : "";
        $("period-description").textContent = [period.description, coverage].filter(Boolean).join(" · ");
        const leader = category => period.leaders[category][metric];
        const leaderCard = (label, category) => {
            const row = leader(category);
            return card(label, row ? row.name : "Unknown", row ? `${format(share(row, metric))}% · ${amount(row, metric)}` : "No tagged listening available", basicBoard(period, category, metric), false);
        };
        $("summary-cards").replaceChildren(
            card("Listening minutes", format(s.minutes), "", basicBoard(period,"albums","seconds")), card("Album plays", format(s.listens), "", basicBoard(period,"albums","listens")),
            card("Unique albums / artists", `${format(s.unique_albums)} / ${format(s.unique_artists)}`, "", basicBoard(period,"artists",metric)),
            leaderCard("Top genre", "genres"), leaderCard("Top decade", "decades"), leaderCard("Top artist", "artists")
        );
        document.querySelectorAll("#music-charts .share-note").forEach(node => {
            node.textContent = metric === "seconds" ? "Share of total listening time" : "Share of total album plays";
        });
        renderShares($("genre-shares"), period.rankings.genres[$("genre-sort").value === "alphabetical" ? "alphabetical" : metric], metric);
        renderShares($("decade-shares"), period.rankings.decades.chronological, metric);
        $("top-artists").replaceChildren(...period.rankings.artists[metric].slice(0, 10).map(row => element("li", `${row.name} — ${amount(row, metric)} (${format(share(row, metric))}%)`)));
        const rows = document.createDocumentFragment();
        for (const album of period.rankings.albums[metric]) {
            const row = element("tr", undefined, "album-entry");
            row.dataset.rank = album.rank;
            const cell = element("td");
            const content = element("div", undefined, "album-cell");
            const image = element("img");
            image.src = album.artwork;
            image.alt = "";
            image.loading = "lazy";
            image.width = image.height = 52;
            // A removed cover must not trigger retry loops or synchronous probes.
            image.addEventListener("error", () => { image.hidden = true; }, { once: true });
            const title = element("div");
            title.append(element("strong", album.name), element("small", album.artist));
            content.append(image, title);
            cell.append(content);
            row.append(element("td", `#${album.rank}`, "album-rank"), cell, element("td", format(album.listens)), element("td", format(album.minutes)));
            rows.append(row);
            const history = currentHistory().by_month[period.id]?.album_history[album.id];
            if (history) {
                const toggle = element("button", "Chart history", "chart-history-toggle");
                toggle.type = "button";
                toggle.setAttribute("aria-label", `Chart history for ${album.artist} — ${album.name}`);
                toggle.setAttribute("aria-expanded", "false");
                const detailRow = element("tr", undefined, "chart-history-row");
                detailRow.hidden = true;
                const detailCell = element("td"); detailCell.colSpan = 4;
                detailRow.append(detailCell);
                toggle.addEventListener("click", () => {
                    const open = detailRow.hidden;
                    if (open && !detailCell.childElementCount) detailCell.append(historyTable(history));
                    detailRow.hidden = !open;
                    toggle.setAttribute("aria-expanded", String(open));
                });
                title.append(toggle);
                rows.append(detailRow);
            }
            if ([5, 10, 25].includes(album.rank)) {
                const divider = element("tr", undefined, "album-divider");
                divider.setAttribute("aria-hidden", "true");
                const line = element("td");
                line.colSpan = 4;
                divider.append(line);
                rows.append(divider);
            }
        }
        $("album-rows").replaceChildren(rows);
        renderInsights(period);
    }

    function category() { return $("trend-category").value; }

    function orderedEntries(group) {
        const sort = listSorts[group];
        const ids = stats.trends.orders[group]?.[sort] || [];
        const entries = ids.map(id => catalogs[group].get(id));
        if (sort === "listens" || sort === "seconds") {
            const period = stats.periods.find(p => p.id === $("period-select").value);
            const values = new Map((period?.rankings[group][sort] || []).map(row => [row.id, row[sort]]));
            entries.sort((a, b) => (values.get(b.id) || 0) - (values.get(a.id) || 0) || a.label.localeCompare(b.label));
        }
        return entries;
    }

    function renderSortOptions() {
        const group = category();
        const choices = group === "decades" ? [["year", "Year (oldest first)"]] : [
            ["listens", "Most played"], ["seconds", "Most listening time"],
            ...(group === "albums" ? [["artist", "Artist (A–Z)"], ["album", "Album (A–Z)"]] : [["name", group === "artists" ? "Artist (A–Z)" : "Genre (A–Z)"]])
        ];
        $("trend-sort").replaceChildren(...choices.map(([value, label]) => {
            const option = element("option", label);
            option.value = value;
            return option;
        }));
        $("trend-sort").value = listSorts[group];
        $("trend-sort").disabled = group === "decades";
    }

    function renderChoices() {
        const group = category();
        const query = $("trend-search").value.trim().toLocaleLowerCase();
        const fragment = document.createDocumentFragment();
        for (const entry of orderedEntries(group)) {
            if (query && !entry.label.toLocaleLowerCase().includes(query)) continue;
            const label = element("label", undefined, "trend-choice");
            const checkbox = element("input");
            checkbox.type = "checkbox";
            checkbox.value = entry.id;
            checkbox.checked = selected[group].has(entry.id);
            checkbox.disabled = selected[group].size >= 5 && !checkbox.checked;
            checkbox.addEventListener("change", () => {
                if (checkbox.checked) selected[group].add(entry.id);
                else selected[group].delete(entry.id);
                $("trend-items").querySelectorAll("input").forEach(input => {
                    input.disabled = selected[group].size >= 5 && !input.checked;
                });
                renderTrend();
            });
            label.append(checkbox, element("span", entry.label));
            fragment.append(label);
        }
        $("trend-items").replaceChildren(fragment);
        if (!$("trend-items").childElementCount) $("trend-items").append(element("p", "No matches.", "chart-note"));
    }

    function svgNode(tag, attributes, text) {
        const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
        for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
        if (text !== undefined) node.textContent = text;
        return node;
    }

    function renderTrend() {
        const metric = $("trend-metric").value;
        const series = orderedEntries(category()).filter(entry => selected[category()].has(entry.id));
        const months = stats.trends.months;
        $("trend-chart").replaceChildren();
        $("trend-legend").replaceChildren();
        $("trend-table").replaceChildren();
        $("trend-message").textContent = !months.length ? "No monthly reports available." : !series.length ? "Select an item to plot its monthly history." : "";
        if (!months.length || !series.length) return;

        // Only coordinate scaling happens here; every plotted value is precomputed.
        const width = 800, height = 350, left = 65, right = 20, top = 25, bottom = 65;
        let maximum = 1;
        for (const entry of series) for (const value of entry.values[metric]) if (value !== null) maximum = Math.max(maximum, value);
        const ceiling = metric.endsWith("share") ? Math.max(5, Math.ceil(maximum / 5) * 5) : Math.ceil(maximum * 1.1);
        const x = index => months.length === 1 ? (left + width - right) / 2 : left + index * (width - left - right) / (months.length - 1);
        const y = value => height - bottom - value * (height - top - bottom) / ceiling;
        const svg = svgNode("svg", { viewBox: `0 0 ${width} ${height}`, class: "trend-svg", role: "img", "aria-labelledby": "trend-svg-title trend-svg-desc" });
        const metricLabel = $("trend-metric").selectedOptions[0].textContent;
        svg.append(svgNode("title", { id: "trend-svg-title" }, `${metricLabel} by month`), svgNode("desc", { id: "trend-svg-desc" }, `${series.map(s => s.label).join("; ")}. Exact monthly values are in the table below. Gaps indicate missing monthly reports.`));
        for (let tick = 0; tick <= 4; tick++) {
            const value = ceiling * tick / 4;
            svg.append(svgNode("line", { x1: left, x2: width - right, y1: y(value), y2: y(value), stroke: "#d7d7cc" }), svgNode("text", { x: left - 10, y: y(value) + 4, "text-anchor": "end", "font-size": 12, fill: "#333" }, format(value)));
        }
        const stride = Math.max(1, Math.ceil(months.length / 8));
        months.forEach((month, index) => {
            if (index % stride === 0 || index === months.length - 1) svg.append(svgNode("text", { x: x(index), y: height - bottom + 24, "text-anchor": index === 0 ? "start" : index === months.length - 1 ? "end" : "middle", "font-size": 12, fill: "#333" }, month.label));
        });
        series.forEach((entry, seriesIndex) => {
            let path = "", penDown = false;
            entry.values[metric].forEach((value, index) => {
                if (value === null) { penDown = false; return; }
                path += `${penDown ? "L" : "M"}${x(index)},${y(value)} `;
                penDown = true;
            });
            svg.append(svgNode("path", { d: path, fill: "none", stroke: colors[seriesIndex], "stroke-width": 2.5, "stroke-dasharray": dashPatterns[seriesIndex] }));
            entry.values[metric].forEach((value, index) => {
                if (value === null) return;
                const point = svgNode("circle", { cx: x(index), cy: y(value), r: 4, fill: colors[seriesIndex] });
                point.append(svgNode("title", {}, `${entry.label} · ${months[index].label}: ${format(value)}${metric.endsWith("share") ? "%" : ""}`));
                svg.append(point);
            });
            const legend = element("span", undefined, "legend-item");
            const swatch = element("span", undefined, "legend-swatch");
            swatch.style.backgroundColor = colors[seriesIndex];
            legend.append(swatch, element("span", entry.label));
            $("trend-legend").append(legend);
        });
        $("trend-chart").append(svg);
        const table = element("table");
        table.append(element("caption", metricLabel));
        const heading = element("tr");
        heading.append(element("th", "Month"), ...series.map(entry => element("th", entry.label)));
        const thead = element("thead");
        thead.append(heading);
        const tbody = element("tbody");
        months.forEach((month, index) => {
            if (month.available && series.every(entry => !entry.values.listens[index])) return;
            const row = element("tr");
            row.append(element("th", month.label), ...series.map(entry => element("td", entry.values[metric][index] === null ? "No report" : format(entry.values[metric][index]))));
            tbody.append(row);
        });
        const totals = element("tr");
        totals.append(element("th", "Total plays"), ...series.map(entry => element("td", format(entry.total_listens))));
        const tfoot = element("tfoot");
        tfoot.append(totals);
        table.append(thead, tbody, tfoot);
        $("trend-table").append(table);
    }

    async function init() {
        try {
            const response = await fetch(root.dataset.statsUrl);
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            stats = await response.json();
            if (stats.schema_version !== 1 || !stats.periods?.length) throw new Error("Unsupported or empty stats file");
            if (!stats.history) { $("chart-status").textContent = "Please rebuild music-stats.json with the updated generator and chart_history.py to load chart records."; return; }
            if (!stats.trends.orders || !Array.isArray(stats.trends.artists) || !stats.periods.every(p => p.rankings.decades.chronological && p.rankings.genres.alphabetical)) {
                $("chart-status").textContent = "Please rebuild music-stats.json with the updated build_music_stats.py to load the new comparison controls.";
                return;
            }
            for (const [kind, label] of [["all", "All time"], ["year", "Whole years"], ["month", "Months"]]) {
                const group = element("optgroup");
                group.label = label;
                for (const period of stats.periods.filter(p => p.kind === kind)) {
                    const option = element("option", period.label);
                    option.value = period.id;
                    group.append(option);
                }
                if (group.childElementCount) $("period-select").append(group);
            }
            $("period-select").value = stats.default_period;
            for (const group of Object.keys(selected)) {
                catalogs[group] = new Map(stats.trends[group].map(entry => [entry.id, entry]));
                stats.trends[group].slice(0, 3).forEach(entry => selected[group].add(entry.id));
            }
            $("period-select").addEventListener("change", () => { renderPeriod(); renderChoices(); renderTrend(); });
            $("ranking-metric").addEventListener("change", renderPeriod);
            $("genre-sort").addEventListener("change", renderPeriod);
            $("trend-category").addEventListener("change", () => {
                $("trend-search").value = "";
                $("trend-search").placeholder = `Filter ${category()}…`;
                renderSortOptions();
                renderChoices();
                renderTrend();
            });
            $("trend-metric").addEventListener("change", renderTrend);
            $("trend-sort").addEventListener("change", () => {
                listSorts[category()] = $("trend-sort").value;
                renderChoices();
                renderTrend();
            });
            $("trend-reset").addEventListener("click", () => {
                selected[category()].clear();
                renderChoices();
                renderTrend();
            });
            $("trend-search").addEventListener("input", renderChoices);
            renderPeriod();
            renderSortOptions();
            renderChoices();
            renderTrend();
            $("stats-updated").textContent = `Stats updated ${new Date(stats.generated_at).toLocaleDateString()}.`;
            $("chart-status").hidden = true;
            $("chart-content").hidden = false;
        } catch (error) {
            $("chart-status").textContent = "The listening report could not be loaded. Please try again later.";
            console.error("Music charts:", error);
        }
    }
    init();
})();
