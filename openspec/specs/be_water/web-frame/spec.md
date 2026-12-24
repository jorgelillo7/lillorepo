# Capability: web-frame

What every page of the site shares: the navigation, the way in, the
mineralization scale, and the page an unknown address gets. How it looks is in
`packages/be_water/web/DESIGN.md`; this file holds what it must do.

- **Source:** `packages/be_water/web/templates/base.html`,
  `packages/be_water/web/templates/_icons.html`,
  `packages/be_water/web/domain.py` (`mineralization_tone`, `scale_position`),
  `packages/be_water/web/app.py` (the 404 handler)
- **Verified by:** `packages/be_water/web/tests/test_routes.py`,
  `packages/be_water/web/tests/test_similarity.py`

---

### Requirement: One navigation that names the page on screen

Every page SHALL carry one `<nav aria-label="Principal">` with the catalogue,
the travel recommender, the community and the profile, plus "Añadir" when
signed in, and the link of the page on screen SHALL carry
`aria-current="page"`. The same list is a tab bar on a phone and a row in the
app bar on a wide screen, without script.

#### Scenario: the current page
- **WHEN** `/comunidad` is rendered **THEN** exactly its link is marked current
- *Verifies:* `test_the_navigation_marks_the_page_on_screen`

### Requirement: Signing in happens on the profile

Signed out, the app bar SHALL offer "Entrar", leading to `/perfil#entrar`,
where the nickname form and, when configured, the Google button sit. The bar
holds no form: on a phone a nickname field and Google's button beside the
navigation pushed controls off the screen.

#### Scenario: the way in
- **WHEN** a signed-out visitor opens any page **THEN** the bar links to
  `/perfil#entrar`, and `/perfil` carries the form that posts to `/login`
- *Verifies:* `test_signed_out_the_bar_leads_to_the_sign_in_on_the_profile`

### Requirement: The mineralization scale places a water inside its own class

`scale_position` SHALL map a dry residue to 0–100 on four equal segments, one
per EU class (under 50, 50–500, 500–1500, 1500 and up mg/L), logarithmic inside
a segment, and SHALL never place a water in a neighbour's segment.
`mineralization_tone` SHALL give each class its colour index, 0 for unknown.

Equal segments keep the four classes readable side by side; a single
logarithmic axis would leave "muy fuerte" a sliver.

#### Scenario: the mark
- **WHEN** waters of 24, 248, 812 and 2210 mg/L are placed **THEN** each mark
  falls inside its class's quarter, and higher residue moves it right
- *Verifies:* `test_the_scale_mark_falls_inside_its_own_class_segment`,
  `test_each_class_has_its_own_tone_and_unknown_is_zero`

### Requirement: A request that fails gets the site's own page

A 400, a 403 or an unhandled failure SHALL show a page of the site, in Spanish, with a
way back to the catalogue, and keep its status code.

#### Scenario: a page whose data cannot be read
- **WHEN** a request raises **THEN** the answer is a 500 with the site's page
- *Verifies:* `test_an_unhandled_failure_gets_the_site_s_own_page`

### Requirement: An unknown address gets the site's own 404 page

Any 404 SHALL render the site's page, inside the frame, with a link back to the
catalogue, and keep the 404 status.

#### Scenario: a water that does not exist
- **WHEN** `/agua/no-existe` is requested **THEN** the answer is 404 and the
  page says it does not exist and links to `/`
- *Verifies:* `test_an_unknown_address_gets_the_site_404_page`
