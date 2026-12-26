// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at https://mozilla.org/MPL/2.0/.

/* the sun where the reader is: its times, its height over the day, and the colors of the sky behind the hills */
function clock(hours) {
  var m = Math.round(hours * 60), h = Math.floor(m / 60);
  return ((h + 11) % 12 + 1) + ":" + ("0" + m % 60).slice(-2) + (h % 24 < 12 ? " AM" : " PM");
}
function drawSun(now) {
  var day = Sun.day(now), hour = now.getHours() + now.getMinutes() / 60, high = day.elev(hour);
  var sky = high > 8 ? ["#8fb4c4", "#e6e2cc"] : high > -6 ? ["#7f92ad", "#efb98a"] : ["#1f2a44", "#4b4f6b"];
  var cv = document.getElementById("arc"), c = cv.getContext("2d"), w = cv.width, base = 150, x;
  function y(h) { return base - day.elev(h) * 1.6; }
  document.getElementById("sun-words").textContent = "Where you are, the sun rises at " + clock(day.rise) + " and sets at " + clock(day.set) + ".";
  document.documentElement.style.setProperty("--sky-top", sky[0]);
  document.documentElement.style.setProperty("--sky-low", sky[1]);
  c.clearRect(0, 0, w, cv.height);
  c.strokeStyle = "#8d7a5f"; c.lineWidth = 2;
  c.beginPath(); c.moveTo(0, base); c.lineTo(w, base); c.stroke();
  c.strokeStyle = "#9e4a26"; c.lineWidth = 5; c.beginPath();
  for (x = 0; x <= w; x += 10) c.lineTo(x, y(x / w * 24));
  c.stroke();
  c.fillStyle = "#9e4a26"; c.beginPath(); c.arc(hour / 24 * w, y(hour), 14, 0, 7); c.fill();
}
drawSun(new Date());
Assets.ready("scene", function (state) { document.documentElement.setAttribute("data-scene", state); });
