<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet
    version="1.0"
    xmlns:xsl="http://www.w3.org/1999/XSL/Transform">

  <xsl:output
      method="html"
      encoding="UTF-8"
      indent="yes"
      doctype-system="about:legacy-compat"/>

  <xsl:strip-space elements="
      ETS HEADER EEBO TEXT FRONT BODY DIV1
      FILEDESC TITLESTMT PUBLICATIONSTMT
      SOURCEDESC BIBLFULL SERIESSTMT
  "/>

  <xsl:key name="notes" match="NOTE[@ID]" use="@ID"/>

  <!-- Document -->

  <xsl:template match="/">
    <html lang="en">
      <head>
        <meta charset="UTF-8"/>
        <meta name="viewport"
              content="width=device-width, initial-scale=1"/>
        <meta name="color-scheme" content="dark"/>
        <title>
          <xsl:value-of select="/ETS/HEADER/FILEDESC/TITLESTMT/TITLE"/>
        </title>
        <style>
          :root {
            color-scheme: dark;
            --page-bg: #10141b;
            --paper: #171e28;
            --paper-raised: #1d2633;
            --ink: #e3e8ef;
            --muted: #a0adbd;
            --subtle: #78879a;
            --rule: #354253;
            --accent: #c5a77c;
            --accent-hover: #e0c49a;
            --link: #9fc5e8;
            --link-hover: #c3def7;
            --deletion: #e39a91;
            --insertion: #b7d7b2;
            --content-width: 900px;
          }

          * { box-sizing: border-box; }

          html {
            background: var(--page-bg);
            scroll-behavior: smooth;
          }

          body {
            margin: 0;
            background: var(--page-bg);
            color: var(--ink);
            font-family: Georgia, "Times New Roman", serif;
            font-size: 17px;
            line-height: 1.8;
            text-rendering: optimizeLegibility;
            -webkit-font-smoothing: antialiased;
          }

          main {
            width: min(var(--content-width), calc(100% - 3rem));
            margin: 2.5rem auto;
            padding: 3.25rem 4rem 4rem;
            background: var(--paper);
            border: 1px solid #293443;
            border-radius: 6px;
            box-shadow: 0 16px 48px #00000035;
          }

          header.document-header {
            padding-bottom: 2rem;
            margin-bottom: 2.75rem;
            border-bottom: 1px solid var(--rule);
          }

          h1 {
            margin: 0 0 1.25rem;
            color: #f0eee8;
            font-size: clamp(1.8rem, 4vw, 2.35rem);
            line-height: 1.25;
            font-weight: normal;
            letter-spacing: -.015em;
          }

          .editor, .publication {
            margin: .35rem 0 0;
            color: var(--muted);
            font-size: .92rem;
            text-align: left;
          }

          .front-matter {
            padding: 0 0 2rem;
            margin: 0 0 3rem;
            border-bottom: 1px solid var(--rule);
            color: #cbd3de;
          }

          section.text-section {
            margin: 0 0 3rem;
            scroll-margin-top: 2rem;
          }

          h2 {
            margin: 0 0 1.2rem;
            color: var(--accent);
            font-size: 1.45rem;
            line-height: 1.35;
            font-weight: normal;
          }

          p {
            margin: 0 0 1.25rem;
            text-align: justify;
            hyphens: auto;
          }

          a {
            color: var(--link);
            text-decoration-color: #6685a4;
            text-underline-offset: .16em;
          }

          a:hover {
            color: var(--link-hover);
            text-decoration-color: currentColor;
          }

          a:focus-visible {
            outline: 2px solid var(--accent);
            outline-offset: 3px;
            border-radius: 2px;
          }

          .foreign {
            font-style: italic;
            color: #d3c5e5;
          }

          sup {
            line-height: 0;
          }

          .page-break {
            display: block;
            margin: 2.25rem 0 1.1rem;
            padding-top: .55rem;
            border-top: 1px solid var(--rule);
            color: var(--subtle);
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: .76rem;
            letter-spacing: .04em;
            text-align: right;
          }

          .milestone {
            display: inline-block;
            margin: 0 .25rem;
            color: var(--subtle);
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: .76rem;
          }

          .marginal-note {
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: .72em;
            vertical-align: super;
          }

          .marginal-note a {
            color: var(--accent);
            text-decoration: none;
          }

          .marginal-note a:hover {
            color: var(--accent-hover);
            text-decoration: underline;
          }

          .footnotes {
            margin-top: 4rem;
            padding-top: 2rem;
            border-top: 1px solid var(--rule);
          }

          .footnotes h2 {
            margin-bottom: 1rem;
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: 1.15rem;
            letter-spacing: .02em;
          }

          .footnotes ol {
            padding-left: 2rem;
          }

          .footnotes li {
            padding: .5rem 0;
            color: var(--muted);
            font-size: .9rem;
            scroll-margin-top: 2rem;
          }

          .footnotes li::marker {
            color: var(--accent);
          }

          .footnotes li a {
            margin-left: .25rem;
            color: var(--accent);
            text-decoration: none;
          }

          ins {
            color: var(--insertion);
            text-decoration: underline;
            text-decoration-style: dotted;
            text-decoration-color: #8eae88;
            text-underline-offset: .18em;
          }

          del {
            color: var(--deletion);
            text-decoration: line-through;
            text-decoration-color: #c77e76;
          }

          .surplus {
            color: var(--muted);
          }

          .bibliographic {
            color: var(--muted);
            font-size: .85rem;
          }

          @media (max-width: 700px) {
            body {
              font-size: 16px;
              line-height: 1.75;
            }

            main {
              width: 100%;
              margin: 0;
              padding: 1.5rem 1.25rem 2.5rem;
              border: 0;
              border-radius: 0;
              box-shadow: none;
            }

            header.document-header {
              margin-bottom: 2rem;
            }

            h1 { font-size: 1.75rem; }
            p { text-align: left; hyphens: none; }
            section.text-section { margin-bottom: 2.5rem; }
          }

          @media (prefers-reduced-motion: reduce) {
            html { scroll-behavior: auto; }
          }

          @media print {
            :root {
              color-scheme: light;
              --page-bg: #ffffff;
              --paper: #ffffff;
              --ink: #111111;
              --muted: #444444;
              --subtle: #555555;
              --rule: #bbbbbb;
              --accent: #493a2b;
              --link: #222222;
            }

            body { background: #ffffff; color: #111111; }
            main {
              width: auto;
              max-width: none;
              margin: 0;
              padding: 0;
              border: 0;
              box-shadow: none;
              background: #ffffff;
            }

            h1 { color: #111111; }
            .foreign, ins, del { color: inherit; }
            a { color: inherit; }
          }
        </style>
      </head>

      <body>
        <main>
          <xsl:apply-templates select="/ETS/HEADER"/>
          <xsl:apply-templates select="/ETS/EEBO/TEXT/FRONT"/>
          <xsl:apply-templates select="/ETS/EEBO/TEXT/BODY"/>
          <xsl:call-template name="footnotes"/>
        </main>
      </body>
    </html>
  </xsl:template>

  <!-- Bibliographic header -->

  <xsl:template match="HEADER">
    <header class="document-header">
      <h1>
        <xsl:value-of select="FILEDESC/TITLESTMT/TITLE"/>
      </h1>

      <p class="editor">
        <xsl:if test="FILEDESC/TITLESTMT/EDITOR">
          Edited by
          <xsl:value-of select="FILEDESC/TITLESTMT/EDITOR"/>
        </xsl:if>
      </p>

      <p class="publication">
        <xsl:value-of select="FILEDESC/PUBLICATIONSTMT/PUBLISHER"/>
        <xsl:if test="FILEDESC/PUBLICATIONSTMT/DATE">
          (<xsl:value-of select="FILEDESC/PUBLICATIONSTMT/DATE"/>)
        </xsl:if>
      </p>
    </header>
  </xsl:template>

  <!-- Front matter -->

  <xsl:template match="FRONT">
    <div class="front-matter">
      <xsl:apply-templates/>
    </div>
  </xsl:template>

  <!-- Main text -->

  <xsl:template match="BODY">
    <div class="main-text">
      <xsl:apply-templates/>
    </div>
  </xsl:template>

  <xsl:template match="DIV1">
    <section class="text-section">
      <xsl:if test="@ID">
        <xsl:attribute name="id">
          <xsl:value-of select="@ID"/>
        </xsl:attribute>
      </xsl:if>
      <xsl:apply-templates/>
    </section>
  </xsl:template>

  <xsl:template match="HEAD">
    <h2><xsl:apply-templates/></h2>
  </xsl:template>

  <xsl:template match="P">
    <p><xsl:apply-templates/></p>
  </xsl:template>

  <!-- Page and section markers -->

  <xsl:template match="PB">
    <span class="page-break">
      <xsl:if test="@N">
        <xsl:text>Page </xsl:text>
        <xsl:value-of select="@N"/>
      </xsl:if>
    </span>
  </xsl:template>

  <xsl:template match="MILESTONE">
    <span class="milestone">
      <xsl:if test="@UNIT = 'page'">
        [Page <xsl:value-of select="@N"/>]
      </xsl:if>
    </span>
  </xsl:template>

  <!-- Language and emphasis -->

  <xsl:template match="SEG[@TYPE = 'foreign']">
    <span class="foreign">
      <xsl:if test="@LANG">
        <xsl:attribute name="lang">
          <xsl:value-of select="@LANG"/>
        </xsl:attribute>
      </xsl:if>
      <xsl:apply-templates/>
    </span>
  </xsl:template>

  <xsl:template match="HI[@REND = 'sup']">
    <sup><xsl:apply-templates/></sup>
  </xsl:template>

  <xsl:template match="HI">
    <em><xsl:apply-templates/></em>
  </xsl:template>

  <!-- Editorial readings -->

  <xsl:template match="CHOICE">
    <span class="choice">
      <xsl:apply-templates select="CORR"/>
      <xsl:if test="SIC">
        <span class="bibliographic"
              title="Original reading">
          <xsl:text> </xsl:text>
          [<xsl:value-of select="SIC"/>]
        </span>
      </xsl:if>
    </span>
  </xsl:template>

  <xsl:template match="CORR">
    <xsl:apply-templates/>
  </xsl:template>

  <xsl:template match="SIC">
    <!-- Rendered by the CHOICE template. -->
  </xsl:template>

  <xsl:template match="ADD">
    <ins><xsl:apply-templates/></ins>
  </xsl:template>

  <xsl:template match="DEL">
    <del><xsl:apply-templates/></del>
  </xsl:template>

  <xsl:template match="SURPLUS">
    <span class="surplus">
      <xsl:apply-templates/>
    </span>
  </xsl:template>

  <!-- Notes -->

  <xsl:template match="NOTE">
    <xsl:choose>
      <xsl:when test="@ID">
        <sup class="marginal-note">
          <a href="#{@ID}" title="View note">
            <xsl:choose>
              <xsl:when test="@N and @N != '*'">
                <xsl:value-of select="@N"/>
              </xsl:when>
              <xsl:otherwise>*</xsl:otherwise>
            </xsl:choose>
          </a>
        </sup>
      </xsl:when>
      <xsl:otherwise>
        <span class="marginal-note">
          (<xsl:apply-templates/>)
        </span>
      </xsl:otherwise>
    </xsl:choose>
  </xsl:template>

  <xsl:template name="footnotes">
    <xsl:if test="/ETS/EEBO/TEXT/BODY//NOTE[@ID]">
      <aside class="footnotes">
        <h2>Notes</h2>
        <ol>
          <xsl:for-each select="/ETS/EEBO/TEXT/BODY//NOTE[@ID]">
            <li id="{@ID}">
              <xsl:apply-templates/>
              <xsl:text> </xsl:text>
              <a href="#" title="Back to text">↩</a>
            </li>
          </xsl:for-each>
        </ol>
      </aside>
    </xsl:if>
  </xsl:template>

  <!-- Default: preserve unhandled textual content -->

  <xsl:template match="text()">
    <xsl:value-of select="."/>
  </xsl:template>

  <xsl:template match="*">
    <xsl:apply-templates/>
  </xsl:template>

</xsl:stylesheet>
