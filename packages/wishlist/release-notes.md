# Wishlist — Release Notes

What changed for whoever opens the list, newest first. 🎁

### **v1.8 - Enter Means Yes (24 December 2026)**

* **⏎ Enter reserves the gift**: it used to close the sheet without reserving and without a word.
* **🎁 A gift that is gone says so**: on a page left open, the list tells you it is no longer there and reads itself again.
* **🔗 An old link still opens the list**: one made for somebody who is no longer on it shows the whole list, not an empty page.
* **🍪 Your reservations stay yours**: the phone remembers them for 400 days from the last one, not from the first.

### **v1.7 - When the List Is Out of Visits (24 December 2026)**

* **💬 The list says why it is empty**: when too many people have opened it in a day, the page says so and at what hour it works again, in the phone's own time, instead of showing nothing.
* **📶 No connection, or the list not answering, each have their own message** and a «Probar otra vez» button.
* **🔒 Never a gift that looks free by mistake**: if the page cannot read who has reserved what, it still shows the gifts, says it cannot, and does not let anyone reserve one for now.
* **✋ A tap that was not saved says so**: reserving, marking bought and the admin's changes tell you when they did not go through.

### **v1.6 - The List Opens Without the Server (23 December 2026)**

* **⚡ The page, its photos and its font come straight from Cloudflare's files**, without running the list's program: a visit spends two of the day's free requests where it spent one per file.
* **🔒 The admin page is no longer a file anyone could ask for**: only the program hands it over, after the password, whatever way its address is written.

### **v1.5 - The Admin Fits a Phone (2 December 2026)**

* **📱 `/admin` on a phone shows one card per gift**, with every button on screen: no more sliding the table sideways to mark a gift bought.
* **🏷️ The same stickers as the list**: «Reservado» and «Comprado» in the admin too.
* **✅ One action leads**: on a reserved gift «Marcar comprado» comes first and full width; «Borrar» is drawn in red.

### **v1.4 - Free at a Glance (2 December 2026)**

* **🏷️ The state is on the photo**: a reserved gift wears a yellow «Reservado» sticker, a bought one a green «Comprado»; the free ones are the clean photos.
* **🎀 Favourites wear a ribbon**: «★ Favorito» in gold across the corner, and a gold edge round the card.
* **📱 More gifts on the first screen**: a shorter banner, filters in single rows that slide sideways, and two gifts per row on a phone.
* **🔤 A rounder title face** for the banner and the stickers, in the spirit of a toy shop.

### **v1.3 - One List for Every Occasion (26 November 2026)**

* **🎉 Ocasión**: from `/admin` you change the title, the subtitle and the look (Christmas red with snow, birthday confetti, or a calm teal), and you rename or switch off each child. A child switched off takes their gifts off the list.
* **🙈 Hide all at once**, then show only what the new occasion needs.
* **🔎 Search by name**: accents and capitals don't matter, and a search can be shared as a link.
* **🏷️ Quieter filter labels.**

### **v1.2 - Filter by Kind, Quicker and Easier to Read (17 November 2026)**

* **🧸 Filter by kind of toy**: cars and tracks, heroes and figures, building and marbles, painting and making, music and stories, home and baby. Only the kinds that child has show, each with how many.
* **⚡ The first photos come first**: the ones on screen when the list opens load at once, the top one ahead of everything else.
* **👓 Easier to read**: the grey text is darker, and text sizes follow the size set on the phone or the browser.
* **🔤 No font from Google**: the title font is served by the list itself, so opening it tells no one else.
* **⌨️ Photo buttons by keyboard**: "Hacer foto" and "Elegir foto" in the admin are real buttons.
* **🔁 Photos kept**: the first list's photos and the font stay in the browser instead of being asked for again.

### **v1.1 - Added From the Shop (12 November 2026)**

A gift used to exist only if someone edited a file and ran a script. Now it is added where the toy is: standing in the shop, from the phone.

* **📱 Gifts from `/admin`**: add, edit, hide and delete a gift, with a photo taken on the spot or picked from the library. Deleting one that somebody already reserved asks first.
* **🧼 A photo never carries where it was taken**: it is cleaned twice — the page redraws it before sending, and the server rebuilds it keeping only the picture — so no location, camera data or anything appended survives.
* **🗃️ The list lives in the database**: the 18 gifts that were there keep their links, their photos and their reservations.
* **🔒 The admin answers only to its own page**: a write must come from the admin page itself, no page can be shown inside another site's frame, and the admin is never cached.
* **🧪 Still to try**: the admin's buttons on a real iPhone, and the first photo stored for real.

### **v1.0 - The List (9 November 2026)**

* **🎄 One list for the family**: photos of the toys, who each one is for, and a button to reserve a gift and mark it bought. Names are optional and only the admin sees them.
