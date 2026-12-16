<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0"
  xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
  xmlns:tei="http://www.tei-c.org/ns/1.0"
  exclude-result-prefixes="tei">

  <xsl:output method="html" encoding="UTF-8" indent="yes" doctype-system="about:legacy-compat"/>
  <xsl:strip-space elements="tei:TEI tei:teiHeader tei:fileDesc tei:titleStmt te:publicationStmt te:sourceDesc te:text te:front te:body te:back te:div te:list te:table te:row"/>
  <xsl:key name="notes" match="tei:note[@xml:id]" use="@xml:id"/>

  <xsl:template match="/">
    <html lang="en"><head>
      <meta charset="UTF-8"/>
      <meta name="viewport" content="width=device-width, initial-scale=1"/>
      <meta name="color-scheme" content="dark"/>
      <title><xsl:call-template name="document-title"/></title>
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
        

          /* TEI-specific structure */
          .document-metadata { margin: 1.5rem 0 0; padding: 1rem 1.2rem; background: var(--paper-raised); border-radius: 4px; color: var(--muted); font: .86rem/1.6 "Segoe UI", Arial, sans-serif; }
          .document-metadata summary { color: var(--accent); cursor: pointer; }
          .document-metadata p { margin: .45rem 0; text-align: left; }
          .tei-div { margin: 2rem 0; }
          .tei-head { margin: 1.8rem 0 1rem; color: var(--accent); font-weight: normal; line-height: 1.35; }
          h3.tei-head { font-size: 1.2rem; }
          h4.tei-head { font-size: 1.05rem; }
          .tei-byline, .tei-dateline, .tei-salute, .tei-signed, .tei-closer { color: var(--muted); }
          .tei-byline, .tei-dateline { text-align: right; }
          .tei-closer { margin: 1.5rem 0; text-align: right; }
          .tei-line { display: block; }
          .tei-list { margin: 1rem 0 1.5rem; padding-left: 2rem; }
          .tei-list li { margin: .35rem 0; }
          .tei-quote { margin: 1.5rem 2rem; color: #cbd3de; }
          .tei-figure { margin: 2rem auto; color: var(--muted); text-align: center; }
          .tei-figdesc { font-size: .9rem; font-style: italic; }
          .tei-note { font-size: .86rem; }
          .tei-gap, .tei-supplied { color: var(--muted); }
          .tei-unclear { text-decoration: underline dotted; text-decoration-color: var(--subtle); }
          .tei-corr { color: var(--insertion); }
          .tei-sic { color: var(--deletion); }
          .tei-table { border-collapse: collapse; width: 100%; margin: 1.5rem 0; }
          .tei-table td, .tei-table th { border: 1px solid var(--rule); padding: .45rem .65rem; }
          .tei-table th { color: var(--accent); }
          @media print { .document-metadata { background: white; } .tei-quote { color: inherit; } }
      </style>
    </head><body><main>
      <xsl:apply-templates select="/tei:TEI/tei:teiHeader"/>
      <xsl:apply-templates select="/tei:TEI/tei:text/tei:front"/>
      <xsl:apply-templates select="/tei:TEI/tei:text/tei:body"/>
      <xsl:apply-templates select="/tei:TEI/tei:text/tei:back"/>
      <xsl:call-template name="footnotes"/>
    </main></body></html>
  </xsl:template>

  <xsl:template name="document-title">
    <xsl:choose>
      <xsl:when test="/tei:TEI/tei:teiHeader/tei:fileDesc/tei:titleStmt/tei:title[1]">
        <xsl:value-of select="normalize-space(/tei:TEI/tei:teiHeader/tei:fileDesc/tei:titleStmt/tei:title[1])"/>
      </xsl:when>
      <xsl:otherwise>EEBO document</xsl:otherwise>
    </xsl:choose>
  </xsl:template>

  <xsl:template match="tei:teiHeader">
    <header class="document-header">
      <h1><xsl:call-template name="document-title"/></h1>
      <xsl:if test="tei:fileDesc/tei:titleStmt/tei:author">
        <p class="editor"><xsl:apply-templates select="tei:fileDesc/tei:titleStmt/tei:author"/></p>
      </xsl:if>
      <xsl:if test="tei:fileDesc/tei:publicationStmt/tei:date or tei:fileDesc/tei:publicationStmt/tei:publisher">
        <p class="publication"><xsl:value-of select="tei:fileDesc/tei:publicationStmt/tei:publisher"/><xsl:if test="tei:fileDesc/tei:publicationStmt/tei:date"><xsl:text> (</xsl:text><xsl:value-of select="tei:fileDesc/tei:publicationStmt/tei:date"/><xsl:text>)</xsl:text></xsl:if></p>
      </xsl:if>
      <details class="document-metadata"><summary>Document information</summary>
        <xsl:apply-templates select="tei:fileDesc/tei:sourceDesc|tei:fileDesc/tei:notesStmt|tei:encodingDesc"/>
      </details>
    </header>
  </xsl:template>

  <xsl:template match="tei:front"><div class="front-matter"><xsl:apply-templates/></div></xsl:template>
  <xsl:template match="tei:body|tei:back"><div class="main-text"><xsl:apply-templates/></div></xsl:template>
  <xsl:template match="tei:div"><section class="tei-div"><xsl:if test="@xml:id"><xsl:attribute name="id"><xsl:value-of select="@xml:id"/></xsl:attribute></xsl:if><xsl:apply-templates/></section></xsl:template>
  <xsl:template match="tei:head"><xsl:variable name="level"><xsl:choose><xsl:when test="ancestor::tei:div[3]">4</xsl:when><xsl:when test="ancestor::tei:div[2]">3</xsl:when><xsl:otherwise>2</xsl:otherwise></xsl:choose></xsl:variable><xsl:element name="h{$level}"><xsl:attribute name="class">tei-head</xsl:attribute><xsl:apply-templates/></xsl:element></xsl:template>
  <xsl:template match="tei:p"><p><xsl:if test="@xml:id"><xsl:attribute name="id"><xsl:value-of select="@xml:id"/></xsl:attribute></xsl:if><xsl:apply-templates/></p></xsl:template>
  <xsl:template match="tei:pb"><span class="page-break"><xsl:if test="@n"><xsl:text>Page </xsl:text><xsl:value-of select="@n"/></xsl:if></span></xsl:template>
  <xsl:template match="tei:lb"><br/></xsl:template>
  <xsl:template match="tei:milestone"><span class="milestone"><xsl:if test="@unit"><xsl:text>[</xsl:text><xsl:value-of select="@unit"/><xsl:if test="@n"><xsl:text> </xsl:text><xsl:value-of select="@n"/></xsl:if><xsl:text>]</xsl:text></xsl:if></span></xsl:template>
  <xsl:template match="tei:hi"><xsl:choose><xsl:when test="contains(concat(' ', normalize-space(@rend), ' '), ' sup ')"><sup><xsl:apply-templates/></sup></xsl:when><xsl:when test="contains(concat(' ', normalize-space(@rend), ' '), ' italic ') or @rend='italics'"><em><xsl:apply-templates/></em></xsl:when><xsl:when test="contains(concat(' ', normalize-space(@rend), ' '), ' bold ')"><strong><xsl:apply-templates/></strong></xsl:when><xsl:otherwise><span class="tei-hi"><xsl:apply-templates/></span></xsl:otherwise></xsl:choose></xsl:template>
  <xsl:template match="tei:foreign"><span class="foreign"><xsl:if test="@xml:lang"><xsl:attribute name="lang"><xsl:value-of select="@xml:lang"/></xsl:attribute></xsl:if><xsl:apply-templates/></span></xsl:template>
  <xsl:template match="tei:choice"><span class="choice"><xsl:choose><xsl:when test="tei:corr"><xsl:apply-templates select="tei:corr"/><xsl:if test="tei:sic"><span class="bibliographic" title="Original reading"> [<xsl:apply-templates select="tei:sic"/>]</span></xsl:if></xsl:when><xsl:when test="tei:reg"><xsl:apply-templates select="tei:reg"/><xsl:if test="tei:orig"><span class="bibliographic"> [<xsl:apply-templates select="tei:orig"/>]</span></xsl:if></xsl:when><xsl:otherwise><xsl:apply-templates/></xsl:otherwise></xsl:choose></span></xsl:template>
  <xsl:template match="tei:add"><ins><xsl:apply-templates/></ins></xsl:template>
  <xsl:template match="tei:del"><del><xsl:apply-templates/></del></xsl:template>
  <xsl:template match="tei:supplied"><span class="tei-supplied">[<xsl:apply-templates/>]</span></xsl:template>
  <xsl:template match="tei:unclear"><span class="tei-unclear"><xsl:apply-templates/></span></xsl:template>
  <xsl:template match="tei:gap"><span class="tei-gap">[...<xsl:if test="@reason"><xsl:text> </xsl:text><xsl:value-of select="@reason"/></xsl:if>]</span></xsl:template>
  <xsl:template match="tei:note"><xsl:choose><xsl:when test="@place='foot' or @place='bottom' or @type='footnote'"><sup class="marginal-note"><a href="#note-{generate-id()}" title="View note">*</a></sup></xsl:when><xsl:otherwise><span class="marginal-note"><xsl:apply-templates/></span></xsl:otherwise></xsl:choose></xsl:template>
  <xsl:template name="footnotes"><xsl:if test="//tei:note[@place='foot' or @place='bottom' or @type='footnote']"><aside class="footnotes"><h2>Notes</h2><ol><xsl:for-each select="//tei:note[@place='foot' or @place='bottom' or @type='footnote']"><li id="note-{generate-id()}"><xsl:apply-templates/><a href="#" title="Back to text">↩</a></li></xsl:for-each></ol></aside></xsl:if></xsl:template>
  <xsl:template match="tei:list"><ul class="tei-list"><xsl:apply-templates/></ul></xsl:template>
  <xsl:template match="tei:item"><li><xsl:apply-templates/></li></xsl:template>
  <xsl:template match="tei:quote|tei:cit"><blockquote class="tei-quote"><xsl:apply-templates/></blockquote></xsl:template>
  <xsl:template match="tei:q"><q><xsl:apply-templates/></q></xsl:template>
  <xsl:template match="tei:byline"><p class="tei-byline"><xsl:apply-templates/></p></xsl:template>
  <xsl:template match="tei:dateline"><p class="tei-dateline"><xsl:apply-templates/></p></xsl:template>
  <xsl:template match="tei:salute"><p class="tei-salute"><xsl:apply-templates/></p></xsl:template>
  <xsl:template match="tei:closer"><div class="tei-closer"><xsl:apply-templates/></div></xsl:template>
  <xsl:template match="tei:signed"><p class="tei-signed"><xsl:apply-templates/></p></xsl:template>
  <xsl:template match="tei:trailer"><p class="bibliographic"><xsl:apply-templates/></p></xsl:template>
  <xsl:template match="tei:figure"><figure class="tei-figure"><xsl:apply-templates/></figure></xsl:template>
  <xsl:template match="tei:figDesc"><figcaption class="tei-figdesc"><xsl:apply-templates/></figcaption></xsl:template>
  <xsl:template match="tei:table"><table class="tei-table"><xsl:apply-templates/></table></xsl:template>
  <xsl:template match="tei:row"><tr><xsl:apply-templates/></tr></xsl:template>
  <xsl:template match="tei:cell"><td><xsl:apply-templates/></td></xsl:template>
  <xsl:template match="tei:author"><xsl:apply-templates/></xsl:template>
  <xsl:template match="tei:title"><xsl:apply-templates/></xsl:template>
  <xsl:template match="tei:sourceDesc|tei:notesStmt|tei:encodingDesc"><div class="bibliographic"><xsl:apply-templates/></div></xsl:template>
  <xsl:template match="tei:ref"><a href="{@target}"><xsl:apply-templates/></a></xsl:template>
  <xsl:template match="tei:ptr"><a href="{@target}"><xsl:value-of select="@target"/></a></xsl:template>
  <xsl:template match="tei:g"><span class="tei-glyph"><xsl:apply-templates/></span></xsl:template>
  <xsl:template match="tei:fw"><span class="milestone"><xsl:apply-templates/></span></xsl:template>
  <xsl:template match="tei:argument|tei:epigraph|tei:opener"><div class="tei-opener"><xsl:apply-templates/></div></xsl:template>
  <xsl:template match="text()"><xsl:value-of select="."/></xsl:template>
  <xsl:template match="*"><xsl:apply-templates/></xsl:template>
</xsl:stylesheet>
