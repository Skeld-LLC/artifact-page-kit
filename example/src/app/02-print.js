// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at https://mozilla.org/MPL/2.0/.

/* the printable copy. The button shows only where files can be saved */
(window.claude && claude.use ? claude.use("downloads") : Promise.resolve(null)).then(function (downloads) {
  var button = document.getElementById("print"), said = document.getElementById("print-said");
  if (!downloads) return;
  button.hidden = false;
  button.addEventListener("click", function () {
    PrintCopy.save(downloads, { filename: "hut-book.html", rootClass: "printcopy" }).then(function () {
      said.textContent = "Saved. Open the file to print it.";
    }, function () {
      said.textContent = "The copy wasn't saved. Try again.";
    });
  });
});
