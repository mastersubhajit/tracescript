"""Traceable comic and manga script writing: a few sentences or a screenplay become a paged script an artist can draw from."""
from tracescript.render import page_svg, save_pages
from tracescript.scriptkit import load_scripts, register, save_scripts, verify, visualize, write, write_many
from tracescript.scriptwriter import art_prompt, report, to_screenplay, to_storyboard

__version__ = '0.1.0'
__all__ = ['write', 'write_many', 'verify', 'visualize', 'register', 'save_scripts', 'load_scripts', 'report', 'to_screenplay',
           'to_storyboard', 'art_prompt', 'page_svg', 'save_pages']
