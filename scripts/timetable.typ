#import "@preview/cetz:0.3.4": canvas, draw

#let data = json("../build/layout.json")
#let metrics = data.metrics

#set page(
  width: metrics.width * 1mm,
  height: metrics.height * 1mm,
  margin: metrics.margin * 1mm,
)
#set text(size: 6pt)
#set par(spacing: 0pt)

#let heading-block() = {
  align(center)[
    #text(
      size: 14pt * metrics.font_scale,
      weight: "bold",
    )[#data.document.title]
    #linebreak()
    #text(
      size: 6.5pt * metrics.font_scale,
      fill: rgb("#55616A"),
    )[#data.document.subtitle]
  ]
}


#let timetable(page-data) = {
  let canvas-height = (
    metrics.axis_height + page-data.body_height
  )
  let body-top = canvas-height - metrics.axis_height

  canvas(length: 1mm, {
    import draw: *

    rect(
      (0, 0),
      (metrics.content_width, canvas-height),
      fill: rgb("#FFFFFF"),
      stroke: none,
    )

    // Shared horizontal time-axis header.
    rect(
      (metrics.day_gutter, body-top),
      (metrics.content_width, canvas-height),
      fill: rgb("#EDF1F1"),
      stroke: none,
    )

    content(
      (0.5, canvas-height - 1.0),
      text(
        size: 3.8pt,
        weight: "bold",
        fill: rgb("#748087"),
      )[DAY / TIME],
      anchor: "north-west",
    )

    for tick in data.ticks {
      let x = metrics.day_gutter + tick.left

      content(
        (x, canvas-height - 1.0),
        text(
  size: 3.7pt * metrics.font_scale,
  fill: rgb("#59666D"),
)[#tick.label]
,
        anchor: "north",
      )

      line(
        (x, body-top),
        (x, canvas-height - 5.2),
        stroke: 0.12mm + rgb("#C9D2D4"),
      )
    }

    for (day-index, day) in page-data.days.enumerate() {
      let day-top = body-top - day.offset
      let day-bottom = day-top - day.row_height
      let day-fill = if calc.even(day-index) {
        rgb("#FAFBFA")
      } else {
        rgb("#F3F6F5")
      }

      // Full-width day body.
      rect(
        (metrics.day_gutter, day-bottom),
        (metrics.content_width, day-top),
        fill: day-fill,
        stroke: none,
      )

      // Day label.
      rect(
        (0, day-bottom),
        (metrics.day_gutter - 1.0, day-top),
        fill: rgb("#29434F"),
        stroke: none,
      )

      content(
        (
          (metrics.day_gutter - 1.0) / 2,
          (day-top + day-bottom) / 2,
        ),
        box(width: (metrics.day_gutter - 3.0) * 1mm)[
          #align(center)[
            #text(
              size: 3.8pt,
              fill: rgb("#DCE5E7"),
            )[#day.weekday]
            #linebreak()
            #text(
              size: 5.1pt,
              weight: "bold",
              fill: rgb("#FFFFFF"),
            )[#day.date_label]
          ]
        ],
        anchor: "center",
      )

      // Hour lines extend through this day's complete height.
      for tick in data.ticks {
        let x = metrics.day_gutter + tick.left
        line(
          (x, day-bottom),
          (x, day-top),
          stroke: 0.12mm + rgb("#DDE3E3"),
        )
      }

      line(
        (0, day-bottom),
        (metrics.content_width, day-bottom),
        stroke: 0.18mm + rgb("#C9D2D4"),
      )

      for event in day.events {
        let event-x = (
          metrics.day_gutter + event.left + 0.25
        )
        let event-width = calc.max(event.width - 0.5, 1.0)
        let event-top = day-top - event.top
        let event-bottom = event-top - event.height

        rect(
          (event-x, event-bottom),
          (event-x + event-width, event-top),
          fill: rgb(event.colour),
          stroke: 0.18mm + rgb("#FFFFFF"),
        )

        let label-size = if event.compact {
          4.4pt
        } else {
          4.9pt
        }
        let detail-size = if event.compact {
          3.4pt
        } else {
          3.8pt
        }

        content(
          (event-x + 0.55, event-top - 0.4),
          box(
            width: calc.max(event-width - 1.0, 1.0) * 1mm,
            height: calc.max(event.height - 0.8, 1.0) * 1mm,
            clip: true,
          )[
            #set text(fill: rgb(event.ink))
            #set par(leading: 0.25em, spacing: 0pt)

            #text(
              size: label-size,
              weight: "bold",
            )[#event.label]
            #linebreak()
            #text(size: detail-size)[#event.start]

            #if event.venue != "" and event.width >= 38 [
              #text(size: detail-size)[ · #event.venue]
            ]

            #if data.document.debug [
              #linebreak()
              #text(size: 3pt)[#event.id]
            ]
          ],
          anchor: "north-west",
        )
      }
    }
  })
}

#for (index, page-data) in data.pages.enumerate() {
  if index > 0 {
    pagebreak()
  }

  heading-block()
  v(1.5mm)
  timetable(page-data)
  v(1mm)

  align(right)[
    #text(size: 4.5pt, fill: rgb("#748087"))[
      Generated from data/events.csv
    ]
  ]
}
