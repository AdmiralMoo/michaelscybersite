/*Statistical values and rankings come from Python. JS renders and plots them.*/
(function () {
    "use strict";
    const root = document.getElementById("music-charts");
    if (!root) {
        return;
    }
    const getElement = function (id) {
        return document.getElementById(id);
    };
    const format = function (value) {
        return Number(value).toLocaleString(undefined, {
            maximumFractionDigits: 1
        });
    };
    const colors = ["#1a8000", "#000080", "#a63710", "#742b8e", "#8b5b00"];
    const dashPatterns = ["", "8 3", "2 3", "10 3 2 3", "5 5"];
    const selected = {
        albums: new Set(),
        artists: new Set(),
        genres: new Set(),
        decades: new Set()
    };
    const listSorts = {
        albums: "listens",
        artists: "listens",
        genres: "listens",
        decades: "year"
    };
    const catalogs = {
    };
    let statistics;
    let activeBoard = null;
    function element(tag, text, className) {
        const node = document.createElement(tag);
        if (text !== undefined) {
            node.textContent = text;
        }
        if (className) {
            node.className = className;
        }
        return node;
    }
    function share(row, metric) {
        if (metric === "seconds") {
            return row.time_share;
        }
        return row.listen_share;
    }
    function amount(row, metric) {
        if (metric === "seconds") {
            return format(row.minutes) + " min";
        }
        return format(row.listens) + " plays";
    }
    function card(label, value, detail, ranking, numeric = true) {
        let valueClass = "stat-value";
        if (numeric) {
            valueClass += " stat-number";
        }
        const summaryCard = element("div", undefined, "stat-card");
        summaryCard.append(element("h3", label));
        summaryCard.append(element("p", String(value), valueClass));
        if (detail) {
            summaryCard.append(element("small", detail));
        }
        summaryCard.setAttribute("role", "button");
        summaryCard.setAttribute("aria-label", label + ": " + value + ". View ranking");
        summaryCard.tabIndex = 0;
        function openRanking() {
            activeBoard = null;
            for (const button of getElement("record-buttons").children) {
                button.setAttribute("aria-pressed", "false");
            }
            showBoard(ranking);
        }
        summaryCard.addEventListener("click", openRanking);
        summaryCard.addEventListener("keydown", function (event) {
            if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                openRanking();
            }
        });
        return summaryCard;
    }

    //Build a plain table from the rows and column names supplied by Python.
    function tableFor(board) {
        const table = element("table");
        const tableHead = element("thead");
        const headerRow = element("tr");
        for (const column of board.columns) {
            const headerCell = element("th", column.label);
            headerCell.scope = "col";
            headerRow.append(headerCell);
        }
        tableHead.append(headerRow);
        const tableBody = element("tbody");
        for (const record of board.rows) {
            const tableRow = element("tr");
            for (const column of board.columns) {
                const value = record[column.key];
                let displayedValue = "—";
                if (value !== null && value !== undefined) {
                    if (column.format === "text" || column.format === "year") {
                        displayedValue = String(value);
                    } else {
                        displayedValue = format(value);
                        if (column.format === "percent") {
                            displayedValue += "%";
                        }
                    }
                }
                tableRow.append(element("td", displayedValue));
            }
            tableBody.append(tableRow);
        }
        if (board.rows.length === 0) {
            const emptyRow = element("tr");
            const emptyCell = element("td", "No qualifying entries in the available reports.");
            emptyCell.colSpan = board.columns.length;
            emptyRow.append(emptyCell);
            tableBody.append(emptyRow);
        }
        table.append(tableHead, tableBody);
        return table;
    }
    function showBoard(board, scroll = true) {
        if (!board) {
            return;
        }
        getElement("ranking-title").textContent = board.title;
        getElement("ranking-description").textContent = board.description;
        getElement("ranking-table").replaceChildren(tableFor(board));
        getElement("ranking-view").hidden = false;
        if (scroll) {
            getElement("ranking-view").scrollIntoView({
                block: "nearest"
            });
        }
    }
    function basicBoard(period, selectedCategory, selectedMetric) {
        let rankingOrder = selectedMetric;
        let description = "Ranked by album plays.";
        if (selectedMetric === "seconds") {
            description = "Ranked by listening time.";
        }
        const columns = [];
        if (selectedCategory === "decades") {
            rankingOrder = "chronological";
            description = "Decades in chronological order.";
        } else {
            columns.push({
                key: "rank",
                label: "Rank",
                format: "number"
            });
        }
        let nameLabel = "Name";
        if (selectedCategory === "albums") {
            nameLabel = "Album";
        }
        columns.push({
            key: "label",
            label: nameLabel,
            format: "text"
        });
        columns.push({
            key: "listens",
            label: "Plays",
            format: "number"
        });
        columns.push({
            key: "minutes",
            label: "Minutes",
            format: "number"
        });
        columns.push({
            key: "share",
            label: "Share",
            format: "percent"
        });
        const rows = [];
        for (const rankingEntry of period.rankings[selectedCategory][rankingOrder]) {
            const tableEntry = Object.assign({
            }, rankingEntry);
            tableEntry.label = rankingEntry.name;
            if (rankingEntry.artist) {
                tableEntry.label = rankingEntry.artist + " — " + rankingEntry.name;
            }
            tableEntry.share = share(rankingEntry, selectedMetric);
            rows.push(tableEntry);
        }
        return {
            title: period.label + " · " + selectedCategory,
            description: description,
            columns: columns,
            rows: rows
        };
    }
    function currentHistory() {
        return statistics.history.by_metric[getElement("ranking-metric").value];
    }

    //Fill the monthly statistics and all-time record buttons.
    function renderInsights(period) {
        const history = currentHistory();
        const month = history.by_month[period.id];
        getElement("monthly-analysis").hidden = !month;
        getElement("monthly-metrics").replaceChildren();
        if (month) {
            getElement("monthly-analysis-note").textContent = period.label + ". “New” means first observed in available logs. Missing prior reports leave turnover and retention unavailable.";
            for (const statistic of month.metrics) {
                const button = element("button", undefined, "navbutton outsideborder monthly-stat");
                button.type = "button";
                let displayedValue = "—";
                if (statistic.value !== null) {
                    if (statistic.unit === "year") {
                        displayedValue = String(statistic.value);
                    } else {
                        displayedValue = format(statistic.value) + statistic.unit;
                    }
                }
                button.append(element("span", statistic.label));
                button.append(element("strong", displayedValue));
                button.append(element("small", statistic.description));
                button.addEventListener("click", function () {
                    activeBoard = {
                        kind: "monthly",
                        key: statistic.id
                    };
                    showBoard(month.boards[statistic.id]);
                });
                getElement("monthly-metrics").append(button);
            }
        }
        const recordNames = [
        ["comebacks", "Comeback of the month"],
        ["one_hit", "One-hit wonders"],
        ["domination", "Chart domination"],
        ["perennials", "Perennial favourites"],
        ["longevity", "Chart longevity"],
        ["number_ones", "Most months at No. 1"],
        ["chart_runs", "Longest chart run"],
        ["no1_runs", "Longest No. 1 run"],
        ["top10", "Most Top 10 appearances"],
        ["resurrections", "Resurrection chart"]
        ];
        getElement("record-buttons").replaceChildren();
        for (const record of recordNames) {
            const recordName = record[0];
            const button = element("button", record[1], "navbutton outsideborder");
            button.type = "button";
            const isSelected = activeBoard && activeBoard.kind === "record" && activeBoard.key === recordName;
            button.setAttribute("aria-pressed", String(Boolean(isSelected)));
            button.addEventListener("click", function () {
                activeBoard = {
                    kind: "record",
                    key: recordName
                };
                renderInsights(period);
                showBoard(recordBoard(history, month, recordName));
            });
            getElement("record-buttons").append(button);
        }
        const coverage = statistics.history.coverage;
        let coverageText = coverage.months + " monthly reports";
        if (coverage.start) {
            coverageText += " · " + coverage.start + " to " + coverage.end;
        }
        coverageText += ". " + statistics.history.definitions.note;
        if (coverage.missing.length > 0) {
            coverageText += " Missing: " + coverage.missing.join(", ") + ".";
        }
        getElement("record-coverage").firstElementChild.textContent = coverageText;
        let displayedBoard = null;
        if (activeBoard) {
            if (activeBoard.kind === "monthly" && month) {
                displayedBoard = month.boards[activeBoard.key];
            } else if (activeBoard.kind === "record") {
                displayedBoard = recordBoard(history, month, activeBoard.key);
            }
        }
        if (displayedBoard) {
            showBoard(displayedBoard, false);
        } else {
            getElement("ranking-view").hidden = true;
        }
    }

    //Show the history that was known by the selected month.
    function historyTable(historyData) {
        const rows = [];
        for (const threshold of [5, 10, 25]) {
            const chartHistory = historyData[String(threshold)];
            let streak = String(chartHistory.streak);
            if (chartHistory.streak_is_minimum) {
                streak += "+";
            }
            let latestMonth = "Never observed";
            let latestMonthsAgo;
            if (chartHistory.latest) {
                latestMonth = chartHistory.latest.month;
                latestMonthsAgo = chartHistory.latest.months_ago;
            }
            let previousMonth = "Never observed";
            let previousMonthsAgo;
            if (chartHistory.previous) {
                previousMonth = chartHistory.previous.month;
                previousMonthsAgo = chartHistory.previous.months_ago;
            }
            rows.push({
                threshold: "Top " + threshold,
                streak: streak,
                latest: latestMonth,
                ago: latestMonthsAgo,
                previous: previousMonth,
                previousAgo: previousMonthsAgo
            });
        }
        const wrapper = element("div", undefined, "album-history-details");
        const note = "History through the selected month. + marks a minimum confirmed streak where earlier reports are unavailable. Previous appearance excludes the selected month.";
        wrapper.append(element("p", note));
        const highlights = element("div", undefined, "history-highlights");
        const firstAppearance = element("div", undefined, "history-highlight");
        firstAppearance.append(element("strong", "First appearance"));
        firstAppearance.append(element("span", historyData.first_appearance || "—"));
        let peakLabel = "—";
        if (historyData.max_monthly_listens != null) {
            peakLabel = format(historyData.max_monthly_listens) + " plays · " + historyData.max_listens_month;
        }
        const peakPlays = element("div", undefined, "history-highlight");
        peakPlays.append(element("strong", "Most listens in a month"), element("span", peakLabel));
        highlights.append(firstAppearance, peakPlays);
        wrapper.append(highlights);
        wrapper.append(tableFor({
            rows: rows,
            columns: [
            {
                key: "threshold",
                label: "Chart",
                format: "text"
            },
            {
                key: "streak",
                label: "Current streak",
                format: "text"
            },
            {
                key: "latest",
                label: "Latest appearance",
                format: "text"
            },
            {
                key: "ago",
                label: "Months ago",
                format: "number"
            },
            {
                key: "previous",
                label: "Previous appearance",
                format: "text"
            },
            {
                key: "previousAgo",
                label: "Months ago",
                format: "number"
            }
            ]
        }));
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
        if (!rows.length) {
            target.append(element("p", "No listening recorded for this period.",
            "chart-note"));
        }
    }

    //Refresh the totals, rankings, and album rows for the selected report.
    function renderPeriod() {
        const period = selectedPeriod();
        const selectedMetric = getElement("ranking-metric").value;
        const summary = period.summary;
        const descriptionParts = [];
        if (period.description) {
            descriptionParts.push(period.description);
        }
        if (period.kind === "year" || period.kind === "all") {
            let reportType = "Annual compilation";
            if (period.kind === "all") {
                reportType = "All-time compilation";
            }
            const firstDate = new Date(period.start + "T00:00:00").toLocaleDateString();
            const lastDate = new Date(period.end + "T00:00:00").toLocaleDateString();
            descriptionParts.push(reportType + " · " + firstDate + " – " + lastDate);
        }
        getElement("period-description").textContent = descriptionParts.join(" · ");
        function leaderCard(label, selectedCategory) {
            const leader = period.leaders[selectedCategory][selectedMetric];
            let displayedName = "Unknown";
            let detail = "No tagged listening available";
            if (leader) {
                displayedName = leader.name;
                detail = format(share(leader, selectedMetric)) + "% · " + amount(leader, selectedMetric);
            }
            return card(label, displayedName, detail, basicBoard(period, selectedCategory, selectedMetric),
            false);
        }
        getElement("summary-cards").replaceChildren(
        card("Listening minutes", format(summary.minutes), "", basicBoard(period, "albums", "seconds")),
        card("Album plays", format(summary.listens), "", basicBoard(period, "albums", "listens")),
        card("Unique albums / artists", format(summary.unique_albums) + " / " + format(summary.unique_artists),
        "", basicBoard(period, "artists", selectedMetric)),
        leaderCard("Top genre", "genres"),
        leaderCard("Top decade", "decades"),
        leaderCard("Top artist", "artists")
        );
        let shareNote = "Share of total album plays";
        if (selectedMetric === "seconds") {
            shareNote = "Share of total listening time";
        }
        for (const note of document.querySelectorAll("#music-charts .share-note")) {
            note.textContent = shareNote;
        }
        let genreOrder = selectedMetric;
        if (getElement("genre-sort").value === "alphabetical") {
            genreOrder = "alphabetical";
        }
        renderShares(getElement("genre-shares"), period.rankings.genres[genreOrder], selectedMetric);
        renderShares(getElement("decade-shares"), period.rankings.decades.chronological, selectedMetric);
        getElement("top-artists").replaceChildren();
        const topArtists = period.rankings.artists[selectedMetric].slice(0, 10);
        for (const artist of topArtists) {
            const artistLabel = artist.name + " — " + amount(artist, selectedMetric) + " (" + format(share(artist,
            selectedMetric)) + "%)";
            getElement("top-artists").append(element("li", artistLabel));
        }
        const albumRows = document.createDocumentFragment();
        const monthlyHistory = currentHistory().by_month[period.id];
        for (const album of period.rankings.albums[selectedMetric]) {
            const albumRow = element("tr", undefined, "album-entry");
            albumRow.dataset.rank = album.rank;
            const albumCell = element("td");
            const albumContent = element("div", undefined, "album-cell");
            const coverImage = element("img");
            coverImage.src = album.artwork;
            coverImage.alt = "";
            coverImage.loading = "lazy";
            coverImage.width = 52;
            coverImage.height = 52;
            coverImage.addEventListener("error", function () {
                coverImage.hidden = true;
            }, {
                once: true
            });
            const title = element("div");
            title.append(element("strong", album.name), element("small", album.artist));
            albumContent.append(coverImage, title);
            albumCell.append(albumContent);
            albumRow.append(element("td", "#" + album.rank, "album-rank"));
            albumRow.append(albumCell, element("td", format(album.listens)), element("td", format(album.minutes)));
            albumRows.append(albumRow);
            if (monthlyHistory && monthlyHistory.album_history[album.id]) {
                const history = monthlyHistory.album_history[album.id];
                const historyButton = element("button", "Chart history", "chart-history-toggle");
                historyButton.type = "button";
                historyButton.setAttribute("aria-label", "Chart history for " + album.artist + " — " + album.name);
                historyButton.setAttribute("aria-expanded", "false");
                const historyRow = element("tr", undefined, "chart-history-row");
                historyRow.hidden = true;
                const historyCell = element("td");
                historyCell.colSpan = 4;
                historyRow.append(historyCell);
                historyButton.addEventListener("click", function () {
                    const openingHistory = historyRow.hidden;
                    if (openingHistory && historyCell.childElementCount === 0) {
                        historyCell.append(historyTable(history));
                    }
                    historyRow.hidden = !openingHistory;
                    historyButton.setAttribute("aria-expanded", String(openingHistory));
                });
                title.append(historyButton);
                albumRows.append(historyRow);
            }
            if ([5, 10, 25].includes(album.rank)) {
                const dividerRow = element("tr", undefined, "album-divider");
                dividerRow.setAttribute("aria-hidden", "true");
                const dividerCell = element("td");
                dividerCell.colSpan = 4;
                dividerRow.append(dividerCell);
                albumRows.append(dividerRow);
            }
        }
        getElement("album-rows").replaceChildren(albumRows);
        renderInsights(period);
    }
    function category() {
        return getElement("trend-category").value;
    }

    //Use the selected report for play/time sorts and keep name sorts alphabetical.
    function orderedEntries(selectedCategory) {
        const selectedSort = listSorts[selectedCategory];
        const orderedIdentifiers = statistics.trends.orders[selectedCategory][selectedSort] || [];
        const comparisonEntries = [];
        for (const identifier of orderedIdentifiers) {
            comparisonEntries.push(catalogs[selectedCategory].get(identifier));
        }
        if (selectedSort === "listens" || selectedSort === "seconds") {
            const periodValues = new Map();
            const period = selectedPeriod();
            if (period) {
                for (const rankingEntry of period.rankings[selectedCategory][selectedSort]) {
                    periodValues.set(rankingEntry.id, rankingEntry[selectedSort]);
                }
            }
            function comparePeriodValues(firstEntry, secondEntry) {
                const firstValue = periodValues.get(firstEntry.id) || 0;
                const secondValue = periodValues.get(secondEntry.id) || 0;
                if (firstValue !== secondValue) {
                    return secondValue - firstValue;
                }
                return firstEntry.label.localeCompare(secondEntry.label);
            }
            comparisonEntries.sort(comparePeriodValues);
        }
        return comparisonEntries;
    }
    function renderSortOptions() {
        const selectedCategory = category();
        let choices = [];
        if (selectedCategory === "decades") {
            choices = [["year", "Year (oldest first)"]];
        } else {
            choices.push(["listens", "Most played"]);
            choices.push(["seconds", "Most listening time"]);
            if (selectedCategory === "albums") {
                choices.push(["artist", "Artist (A–Z)"]);
                choices.push(["album", "Album (A–Z)"]);
            } else if (selectedCategory === "artists") {
                choices.push(["name", "Artist (A–Z)"]);
            } else {
                choices.push(["name", "Genre (A–Z)"]);
            }
        }
        const sortControl = getElement("trend-sort");
        sortControl.replaceChildren();
        for (const choice of choices) {
            const option = element("option", choice[1]);
            option.value = choice[0];
            sortControl.append(option);
        }
        sortControl.value = listSorts[selectedCategory];
        sortControl.disabled = selectedCategory === "decades";
    }

    //Rebuild the checkboxes without losing which items are selected.
    function renderChoices() {
        const group = category();
        const query = getElement("trend-search").value.trim().toLocaleLowerCase();
        const fragment = document.createDocumentFragment();
        for (const entry of orderedEntries(group)) {
            if (query && !entry.label.toLocaleLowerCase().includes(query)) {
                continue;
            }
            const label = element("label", undefined, "trend-choice");
            const checkbox = element("input");
            checkbox.type = "checkbox";
            checkbox.value = entry.id;
            checkbox.checked = selected[group].has(entry.id);
            checkbox.disabled = selected[group].size >= 5 && !checkbox.checked;
            checkbox.addEventListener("change", function () {
                if (checkbox.checked) {
                    selected[group].add(entry.id);
                }
                else {
                    selected[group].delete(entry.id);
                }
                for (const input of getElement("trend-items").querySelectorAll("input")) {
                    input.disabled = selected[group].size >= 5 && !input.checked;
                }
                renderTrend();
            });
            label.append(checkbox, element("span", entry.label));
            fragment.append(label);
        }
        getElement("trend-items").replaceChildren(fragment);
        if (!getElement("trend-items").childElementCount) {
            getElement("trend-items").append(element("p",
            "No matches.", "chart-note"));
        }
    }
    function svgNode(tag, attributes, text) {
        const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
        for (const [key, value] of Object.entries(attributes)) {
            node.setAttribute(key, value);
        }
        if (text !== undefined) {
            node.textContent = text;
        }
        return node;
    }

    //Draw the selected monthly series and build the exact-values table below it.
    function renderTrend() {
        const selectedMetric = getElement("trend-metric").value;
        const series = [];
        for (const comparisonEntry of orderedEntries(category())) {
            if (selected[category()].has(comparisonEntry.id)) {
                series.push(comparisonEntry);
            }
        }
        const months = statistics.trends.months;
        getElement("trend-chart").replaceChildren();
        getElement("trend-legend").replaceChildren();
        getElement("trend-table").replaceChildren();
        getElement("trend-message").textContent = "";
        if (months.length === 0) {
            getElement("trend-message").textContent = "No monthly reports available.";
            return;
        }
        if (series.length === 0) {
            getElement("trend-message").textContent = "Select an item to plot its monthly history.";
            return;
        }
        const chartWidth = 800;
        const chartHeight = 350;
        const leftPadding = 65;
        const rightPadding = 20;
        const topPadding = 25;
        const bottomPadding = 65;
        let highestValue = 1;
        for (const comparisonEntry of series) {
            for (const value of comparisonEntry.values[selectedMetric]) {
                if (value !== null) {
                    highestValue = Math.max(highestValue, value);
                }
            }
        }
        let chartCeiling = Math.ceil(highestValue * 1.1);
        if (selectedMetric.endsWith("share")) {
            chartCeiling = Math.max(5, Math.ceil(highestValue / 5) * 5);
        }
        function horizontalPosition(monthIndex) {
            if (months.length === 1) {
                return (leftPadding + chartWidth - rightPadding) / 2;
            }
            return leftPadding + monthIndex * (chartWidth - leftPadding - rightPadding) / (months.length - 1);
        }
        function verticalPosition(value) {
            const drawingHeight = chartHeight - topPadding - bottomPadding;
            return chartHeight - bottomPadding - value * drawingHeight / chartCeiling;
        }
        const chart = svgNode("svg", {
            viewBox: "0 0 " + chartWidth + " " + chartHeight,
            class: "trend-svg",
            role: "img",
            "aria-labelledby": "trend-svg-title trend-svg-desc"
        });
        const metricLabel = getElement("trend-metric").selectedOptions[0].textContent;
        const seriesNames = [];
        for (const comparisonEntry of series) {
            seriesNames.push(comparisonEntry.label);
        }
        const chartDescription = seriesNames.join("; ") + ". Exact monthly values are in the table below. Gaps indicate missing monthly reports.";
        chart.append(svgNode("title", {
            id: "trend-svg-title"
        }, metricLabel + " by month"));
        chart.append(svgNode("desc", {
            id: "trend-svg-desc"
        }, chartDescription));
        //Draw five grid lines and their value labels.
        for (let tickIndex = 0; tickIndex <= 4; tickIndex++) {
            const value = chartCeiling * tickIndex / 4;
            chart.append(svgNode("line", {
                x1: leftPadding,
                x2: chartWidth - rightPadding,
                y1: verticalPosition(value),
                y2: verticalPosition(value),
                stroke: "#d7d7cc"
            }));
            chart.append(svgNode("text", {
                x: leftPadding - 10,
                y: verticalPosition(value) + 4,
                "text-anchor": "end",
                "font-size": 12,
                fill: "#333"
            }, format(value)));
        }
        const labelSpacing = Math.max(1, Math.ceil(months.length / 8));
        for (let monthIndex = 0; monthIndex < months.length; monthIndex++) {
            if (monthIndex % labelSpacing !== 0 && monthIndex !== months.length - 1) {
                continue;
            }
            let textAlignment = "middle";
            if (monthIndex === 0) {
                textAlignment = "start";
            } else if (monthIndex === months.length - 1) {
                textAlignment = "end";
            }
            chart.append(svgNode("text", {
                x: horizontalPosition(monthIndex),
                y: chartHeight - bottomPadding + 24,
                "text-anchor": textAlignment,
                "font-size": 12,
                fill: "#333"
            }, months[monthIndex].label));
        }
        for (let seriesIndex = 0; seriesIndex < series.length; seriesIndex++) {
            const comparisonEntry = series[seriesIndex];
            const monthlyValues = comparisonEntry.values[selectedMetric];
            let path = "";
            let penDown = false;
            for (let monthIndex = 0; monthIndex < monthlyValues.length; monthIndex++) {
                const value = monthlyValues[monthIndex];
                if (value === null) {
                    penDown = false;
                    continue;
                }
                let drawingCommand = "M";
                if (penDown) {
                    drawingCommand = "L";
                }
                path += drawingCommand + horizontalPosition(monthIndex) + "," + verticalPosition(value) + " ";
                penDown = true;
            }
            chart.append(svgNode("path", {
                d: path,
                fill: "none",
                stroke: colors[seriesIndex],
                "stroke-width": 2.5,
                "stroke-dasharray": dashPatterns[seriesIndex]
            }));
            for (let monthIndex = 0; monthIndex < monthlyValues.length; monthIndex++) {
                const value = monthlyValues[monthIndex];
                if (value === null) {
                    continue;
                }
                const point = svgNode("circle", {
                    cx: horizontalPosition(monthIndex),
                    cy: verticalPosition(value),
                    r: 4,
                    fill: colors[seriesIndex]
                });
                let displayedValue = format(value);
                if (selectedMetric.endsWith("share")) {
                    displayedValue += "%";
                }
                point.append(svgNode("title", {
                }, comparisonEntry.label + " · " + months[monthIndex].label + ": " + displayedValue));
                chart.append(point);
            }
            const legend = element("span", undefined, "legend-item");
            const swatch = element("span", undefined, "legend-swatch");
            swatch.style.backgroundColor = colors[seriesIndex];
            legend.append(swatch, element("span", comparisonEntry.label));
            getElement("trend-legend").append(legend);
        }
        getElement("trend-chart").append(chart);
        renderMonthlyValues(series, months, selectedMetric, metricLabel);
    }
    async function init() {
        try {
            const response = await fetch(root.dataset.statsUrl);
            if (!response.ok) {
                throw new Error("HTTP " + response.status);
            }
            statistics = await response.json();
            if (statistics.schema_version !== 1 || !statistics.periods || statistics.periods.length === 0) {
                throw new Error("Unsupported or empty stats file");
            }
            if (!statistics.history) {
                getElement("chart-status").textContent = "Please rebuild music-stats.json with the updated generator and chart_history.py to load chart records.";
                return;
            }
            let hasComparisonData = Boolean(statistics.trends.orders);
            if (!Array.isArray(statistics.trends.artists)) {
                hasComparisonData = false;
            }
            for (const period of statistics.periods) {
                if (!period.rankings.decades.chronological || !period.rankings.genres.alphabetical) {
                    hasComparisonData = false;
                }
            }
            if (!hasComparisonData) {
                getElement("chart-status").textContent = "Please rebuild music-stats.json with the updated build_music_stats.py to load the new comparison controls.";
                return;
            }
            const periodTypes = [["all", "All time"], ["year", "Whole years"], ["month", "Months"]];
            for (const periodType of periodTypes) {
                const optionGroup = element("optgroup");
                optionGroup.label = periodType[1];
                for (const period of statistics.periods) {
                    if (period.kind !== periodType[0]) {
                        continue;
                    }
                    const option = element("option", period.label);
                    option.value = period.id;
                    optionGroup.append(option);
                }
                if (optionGroup.childElementCount > 0) {
                    getElement("period-select").append(optionGroup);
                }
            }
            getElement("period-select").value = statistics.default_period;
            for (const categoryName of Object.keys(selected)) {
                catalogs[categoryName] = new Map();
                const comparisonEntries = statistics.trends[categoryName];
                for (let entryIndex = 0; entryIndex < comparisonEntries.length; entryIndex++) {
                    const comparisonEntry = comparisonEntries[entryIndex];
                    catalogs[categoryName].set(comparisonEntry.id, comparisonEntry);
                    if (categoryName !== "albums" && entryIndex < 3) {
                        selected[categoryName].add(comparisonEntry.id);
                    }
                }
            }
            selectPeriodTopAlbums();
            getElement("period-select").addEventListener("change", function () {
                selectPeriodTopAlbums();
                renderPeriod();
                renderChoices();
                renderTrend();
            });
            getElement("ranking-metric").addEventListener("change", renderPeriod);
            getElement("genre-sort").addEventListener("change", renderPeriod);
            getElement("trend-category").addEventListener("change", function () {
                getElement("trend-search").value = "";
                getElement("trend-search").placeholder = "Filter " + category() + "…";
                renderSortOptions();
                renderChoices();
                renderTrend();
            });
            getElement("trend-metric").addEventListener("change", renderTrend);
            getElement("trend-sort").addEventListener("change", function () {
                listSorts[category()] = getElement("trend-sort").value;
                renderChoices();
                renderTrend();
            });
            getElement("trend-reset").addEventListener("click", function () {
                selected[category()].clear();
                renderChoices();
                renderTrend();
            });
            getElement("trend-search").addEventListener("input", renderChoices);
            renderPeriod();
            renderSortOptions();
            renderChoices();
            renderTrend();
            const updatedDate = new Date(statistics.generated_at).toLocaleDateString();
            getElement("stats-updated").textContent = "Stats updated " + updatedDate + ".";
            getElement("chart-status").hidden = true;
            getElement("chart-content").hidden = false;
        } catch (error) {
            getElement("chart-status").textContent = "The listening report could not be loaded. Please try again later.";
            console.error("Music charts:", error);
        }
    }
    function recordBoard(history, month, recordName) {
        if (month && (recordName === "comebacks" || recordName === "resurrections")) {
            return month.boards[recordName];
        }
        return history.boards[recordName];
    }
    //Start each report with its three most-played albums in the comparison chart.
    function selectPeriodTopAlbums() {
        selected.albums.clear();
        const period = selectedPeriod();
        if (!period) {
            return;
        }
        for (const album of period.rankings.albums.listens) {
            if (catalogs.albums.has(album.id)) {
                selected.albums.add(album.id);
            }
            if (selected.albums.size === 3) {
                break;
            }
        }
    }

    function selectedPeriod() {
        const selectedIdentifier = getElement("period-select").value;
        for (const period of statistics.periods) {
            if (period.id === selectedIdentifier) {
                return period;
            }
        }
        return null;
    }
    function renderMonthlyValues(series, months, selectedMetric, metricLabel) {
        const table = element("table");
        table.append(element("caption", metricLabel));
        const headerRow = element("tr");
        headerRow.append(element("th", "Month"));
        for (const comparisonEntry of series) {
            headerRow.append(element("th", comparisonEntry.label));
        }
        const tableHead = element("thead");
        tableHead.append(headerRow);
        const tableBody = element("tbody");
        for (let monthIndex = 0; monthIndex < months.length; monthIndex++) {
            const month = months[monthIndex];
            let hasPlays = false;
            for (const comparisonEntry of series) {
                if (comparisonEntry.values.listens[monthIndex]) {
                    hasPlays = true;
                }
            }
            if (month.available && !hasPlays) {
                continue;
            }
            const tableRow = element("tr");
            tableRow.append(element("th", month.label));
            for (const comparisonEntry of series) {
                const value = comparisonEntry.values[selectedMetric][monthIndex];
                let displayedValue = "No report";
                if (value !== null) {
                    displayedValue = format(value);
                }
                tableRow.append(element("td", displayedValue));
            }
            tableBody.append(tableRow);
        }
        const totalRow = element("tr");
        totalRow.append(element("th", "Total plays"));
        for (const comparisonEntry of series) {
            totalRow.append(element("td", format(comparisonEntry.total_listens)));
        }
        const tableFoot = element("tfoot");
        tableFoot.append(totalRow);
        table.append(tableHead, tableBody, tableFoot);
        getElement("trend-table").append(table);
    }
    init();
})();
