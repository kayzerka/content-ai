/*
   * Horary canonical chart SVG renderer.
   *
   * PRESENTATION CONTRACT
   * ---------------------
   * Input coordinates come exclusively from analysis.chart.
   *
   * This module MAY:
   *   - project canonical longitudes into SVG coordinates;
   *   - derive zodiac sign / degree labels from longitude;
   *   - display canonical cusps, ASC, MC and planets;
   *   - derive retrograde display from canonical speed_longitude.
   *
   * This module MUST NOT:
   *   - calculate astronomical positions;
   *   - resolve doctrinal houses/significators;
   *   - classify applying/separating;
   *   - invent or recalculate horary orb policy;
   *   - alter Engine evidence.
   */

  const NS = 'http://www.w3.org/2000/svg';

  const SIGNS = Object.freeze([
    '♈', '♉', '♊', '♋', '♌', '♍',
    '♎', '♏', '♐', '♑', '♒', '♓'
  ]);

  const PLANET_GLYPHS = Object.freeze({
    Sun: '☉',
    Moon: '☽',
    Mercury: '☿',
    Venus: '♀',
    Mars: '♂',
    Jupiter: '♃',
    Saturn: '♄'
  });

  function finiteNumber(value, name) {
    const n = Number(value);

    if (!Number.isFinite(n)) {
      throw new TypeError(`${name} must be a finite number`);
    }

    return n;
  }

  function normalizeLongitude(value) {
    const n = finiteNumber(value, 'longitude');
    return ((n % 360) + 360) % 360;
  }

  function projectLongitude(longitude, radius, cx, cy, referenceLongitude = 0) {
    const lon = normalizeLongitude(longitude);
    const reference = normalizeLongitude(referenceLongitude);

    /*
     * SVG y-axis points downward.
     * 0° Aries is placed at the left side of the wheel.
     *
     * This is presentation geometry only.
     */
    const theta = (180 - (lon - reference)) * Math.PI / 180;

    return Object.freeze({
      x: cx + radius * Math.cos(theta),
      y: cy - radius * Math.sin(theta)
    });
  }

  function zodiacPosition(longitude) {
    const lon = normalizeLongitude(longitude);
    const signIndex = Math.floor(lon / 30);
    const degree = lon - signIndex * 30;

    return Object.freeze({
      signIndex,
      sign: SIGNS[signIndex],
      degree
    });
  }

  function validateChart(chart) {
    if (!chart || typeof chart !== 'object') {
      throw new TypeError('canonical chart object is required');
    }

    if (!Array.isArray(chart.cusps) || chart.cusps.length !== 12) {
      throw new TypeError('canonical chart must contain exactly 12 cusps');
    }

    if (!chart.planets || typeof chart.planets !== 'object') {
      throw new TypeError('canonical chart planets are required');
    }

    chart.cusps.forEach((value, index) => {
      finiteNumber(value, `cusp ${index + 1}`);
    });

    finiteNumber(chart.asc, 'asc');
    finiteNumber(chart.mc, 'mc');

    for (const [name, planet] of Object.entries(chart.planets)) {
      if (!planet || typeof planet !== 'object') {
        throw new TypeError(`planet ${name} must be an object`);
      }

      finiteNumber(planet.longitude, `${name}.longitude`);
      finiteNumber(planet.speed_longitude, `${name}.speed_longitude`);
    }

    return chart;
  }

  function svgNode(name, attrs = {}) {
    const el = document.createElementNS(NS, name);

    for (const [key, value] of Object.entries(attrs)) {
      el.setAttribute(key, String(value));
    }

    return el;
  }

  function textNode(text, attrs = {}) {
    const el = svgNode('text', attrs);
    el.textContent = text;
    return el;
  }

  function renderHoraryChartSvg(chart, options = {}) {
    validateChart(chart);

    const size = finiteNumber(options.size ?? 720, 'size');
    const cx = size / 2;
    const cy = size / 2;

    const outerRadius = size * 0.46;
    const zodiacRadius = size * 0.405;
    const cuspInnerRadius = size * 0.245;
    const planetRadius = size * 0.335;

    const svg = svgNode('svg', {
      viewBox: `0 0 ${size} ${size}`,
      role: 'img',
      'aria-label': 'Хорарна карта'
    });

    svg.classList.add('horary-chart-svg');

    svg.append(
      svgNode('circle', {
        cx,
        cy,
        r: outerRadius,
        fill: 'none',
        stroke: 'currentColor'
      })
    );

    svg.append(
      svgNode('circle', {
        cx,
        cy,
        r: zodiacRadius,
        fill: 'none',
        stroke: 'currentColor',
        'stroke-opacity': 0.45
      })
    );

    /*
     * Zodiac divisions.
     * Pure presentation projection from canonical 0..360 geometry.
     */
    for (let i = 0; i < 12; i += 1) {
      const longitude = i * 30;

      const outer = projectLongitude(
        longitude,
        outerRadius,
        cx,
        cy,
        chart.asc
      );

      const inner = projectLongitude(
        longitude,
        zodiacRadius,
        cx,
        cy,
        chart.asc
      );

      svg.append(
        svgNode('line', {
          x1: inner.x,
          y1: inner.y,
          x2: outer.x,
          y2: outer.y,
          stroke: 'currentColor',
          'stroke-opacity': 0.55
        })
      );

      const label = projectLongitude(
        longitude + 15,
        (outerRadius + zodiacRadius) / 2,
        cx,
        cy,
        chart.asc
      );

      svg.append(
        textNode(SIGNS[i], {
          x: label.x,
          y: label.y,
          'text-anchor': 'middle',
          'dominant-baseline': 'middle',
          'font-size': size * 0.034
        })
      );
    }

    /*
     * Canonical house cusps.
     * IMPORTANT: we draw Engine cusp coordinates only.
     * We do NOT resolve planet houses here.
     */
    chart.cusps.forEach((longitude, index) => {
      const outer = projectLongitude(
        longitude,
        zodiacRadius,
        cx,
        cy,
        chart.asc
      );

      const line = svgNode('line', {
        x1: cx,
        y1: cy,
        x2: outer.x,
        y2: outer.y,
        stroke: 'currentColor',
        'stroke-width': index === 0 ? 2.5 : 1.1,
        'stroke-opacity': index === 0 ? 1 : 0.65
      });

      line.dataset.house = String(index + 1);
      line.dataset.longitude = String(longitude);

      svg.append(line);

      const nextLongitude = chart.cusps[(index + 1) % 12];
      const houseArc =
        (normalizeLongitude(nextLongitude) - normalizeLongitude(longitude) + 360) % 360;
      const houseMidLongitude = normalizeLongitude(longitude + houseArc / 2);

      const houseNumberPosition = projectLongitude(
        houseMidLongitude,
        cuspInnerRadius * 0.58,
        cx,
        cy,
        chart.asc
      );

      svg.append(
        textNode(String(index + 1), {
          x: houseNumberPosition.x,
          y: houseNumberPosition.y,
          'text-anchor': 'middle',
          'dominant-baseline': 'middle',
          'font-size': size * 0.026,
          'font-weight': '600',
          'data-house': String(index + 1)
        })
      );
    });

    /*
     * ASC / MC markers.
     */
    for (const [label, longitude] of [
      ['ASC', chart.asc],
      ['DSC', normalizeLongitude(chart.asc + 180)],
      ['MC', chart.mc],
      ['IC', normalizeLongitude(chart.mc + 180)]
    ]) {
      const p = projectLongitude(
        longitude,
        outerRadius + size * 0.018,
        cx,
        cy,
        chart.asc
      );

      svg.append(
        textNode(label, {
          x: p.x,
          y: p.y,
          'text-anchor': 'middle',
          'dominant-baseline': 'middle',
          'font-size': size * 0.018,
          'font-weight': '700'
        })
      );
    }

    /*
     * Canonical planets.
     *
     * No doctrine is inferred here.
     */
    for (const [name, planet] of Object.entries(chart.planets)) {
      const p = projectLongitude(
        planet.longitude,
        planetRadius,
        cx,
        cy,
        chart.asc
      );

      const zodiac = zodiacPosition(planet.longitude);
      const retrograde =
        finiteNumber(
          planet.speed_longitude,
          `${name}.speed_longitude`
        ) < 0;

      const group = svgNode('g', {
        transform: `translate(${p.x} ${p.y})`
      });

      group.dataset.planet = name;
      group.dataset.longitude = String(planet.longitude);

      group.append(
        textNode(
          PLANET_GLYPHS[name] ?? name,
          {
            x: 0,
            y: 0,
            'text-anchor': 'middle',
            'dominant-baseline': 'middle',
            'font-size': size * 0.034
          }
        )
      );

      if (retrograde) {
        group.append(
          textNode('℞', {
            x: size * 0.018,
            y: size * 0.018,
            'font-size': size * 0.014
          })
        );
      }

      const title = svgNode('title');

      title.textContent =
        `${name}: ` +
        `${zodiac.sign} ${zodiac.degree.toFixed(2)}°` +
        (retrograde ? ' ℞' : '');

      group.append(title);
      svg.append(group);
    }

    return svg;
  }

  export {
  renderHoraryChartSvg,
  projectLongitude,
  zodiacPosition
};
