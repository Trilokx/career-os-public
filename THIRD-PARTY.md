# Third-party components

Career OS builds on the following work. Each remains under its own license.

| Component | Used for | License |
|---|---|---|
| [ats-scrapers](https://github.com/kalil0321/ats-scrapers) by Kalil Bouzigues | Hosted ATS vacancy data for the radar | [MIT](https://github.com/kalil0321/ats-scrapers/blob/main/LICENSE) |
| [humanizer](https://github.com/blader/humanizer) by Siqi Chen | Style pass that removes AI tells from letters (`careeros/prompts/humanizer.md`) | MIT, included as `careeros/prompts/humanizer.LICENSE` |

Career OS integrates the ats-scrapers package and data contract; it does not claim authorship of its provider scrapers. Other dependencies are declared in `pyproject.toml` and `web/package.json` under their own licenses.

Package licenses do not grant rights to redistribute vacancy datasets or employer content. Career OS fetches source data at runtime and ships only fictional demo and test data.
