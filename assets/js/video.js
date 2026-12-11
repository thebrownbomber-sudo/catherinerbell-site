// Click-to-play YouTube embeds (see _includes/video-embed.html). The page
// ships only a thumbnail link; the YouTube player (and its cookies/scripts)
// loads when the visitor chooses to play, using youtube-nocookie.com.
(function () {
  "use strict";
  Array.prototype.forEach.call(document.querySelectorAll("a[data-youtube-id]"), function (link) {
    link.addEventListener("click", function (e) {
      var id = link.getAttribute("data-youtube-id");
      if (!/^[\w-]{6,20}$/.test(id)) return; // fall back to opening YouTube
      e.preventDefault();
      var frame = document.createElement("iframe");
      frame.src = "https://www.youtube-nocookie.com/embed/" + id + "?autoplay=1&rel=0";
      frame.title = link.getAttribute("data-title") || "Video";
      frame.allow = "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share";
      frame.referrerPolicy = "strict-origin-when-cross-origin";
      frame.allowFullscreen = true;
      link.parentNode.replaceChild(frame, link);
      frame.focus();
    });
  });
})();
