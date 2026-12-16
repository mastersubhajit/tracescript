"""A chronological, non-linear story script writer: a few sentences or a screenplay become a paged comic or manga script
whose panels keep their place in story time (now, past, future, meanwhile, dream, loop), ready for an artist or an image model."""
from tracescript.api import check, plan, story_graph
from tracescript.api import render as render_script
from tracescript.render import page_svg, save_pages
from tracescript.scriptkit import load_scripts, register, save_scripts, verify, visualize, write, write_many
from tracescript.scriptwriter import art_prompt, report, shot_phrase, to_screenplay, to_storyboard
from tracescript.vision import check_page, shot_from_boxes

__version__ = '0.1.0'
__all__ = ['write', 'write_many', 'verify', 'visualize', 'register', 'save_scripts', 'load_scripts', 'report', 'to_screenplay',
           'to_storyboard', 'art_prompt', 'page_svg', 'save_pages', 'plan', 'story_graph', 'render_script', 'check', 'check_page',
           'shot_phrase', 'shot_from_boxes']
