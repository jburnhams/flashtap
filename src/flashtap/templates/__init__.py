"""DB-backed round templates, generator registry, seeding, verification helpers, and portable release bundles.

Re-exports are resolved lazily so submodules (`helpers`, `domains.*`, `pool_pick`) can be imported from `rounds.py`
and `voice.py` without triggering circular imports.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from flashtap.templates.export import export_release_bundle, import_release_bundle
    from flashtap.templates.registry import (
        INTERACTIVE_MECHANICS,
        LegacyParams,
        PoolPickParams,
        default_registry,
        strip_icon_prefix,
    )
    from flashtap.templates.runtime import (
        BuiltTemplateRound,
        RuntimeTemplate,
        TemplateCheckIn,
        TemplateCheckOut,
        TemplateRoundOut,
        blind_built_round,
        build_template_round,
        built_round_to_api,
        candidate_key,
        check_template_response,
        expand_candidates,
        fallback_runtime_templates,
        has_db_templates,
        load_runtime_templates,
        split_candidate_key,
    )
    from flashtap.templates.seed import (
        LEGACY_SKILL_ALIASES,
        NATIVE_BUILDERS,
        PACK_SKILL_ALIASES,
        build_verification_context,
        canonical_skill,
        legacy_to_template,
        pack_skill,
        seed_database,
        spec_to_template,
    )

_EXPORTS: dict[str, str] = {
    "export_release_bundle": "flashtap.templates.export",
    "import_release_bundle": "flashtap.templates.export",
    "INTERACTIVE_MECHANICS": "flashtap.templates.registry",
    "LegacyParams": "flashtap.templates.registry",
    "PoolPickParams": "flashtap.templates.registry",
    "default_registry": "flashtap.templates.registry",
    "strip_icon_prefix": "flashtap.templates.registry",
    "BuiltTemplateRound": "flashtap.templates.runtime",
    "RuntimeTemplate": "flashtap.templates.runtime",
    "TemplateCheckIn": "flashtap.templates.runtime",
    "TemplateCheckOut": "flashtap.templates.runtime",
    "TemplateRoundOut": "flashtap.templates.runtime",
    "blind_built_round": "flashtap.templates.runtime",
    "build_template_round": "flashtap.templates.runtime",
    "built_round_to_api": "flashtap.templates.runtime",
    "candidate_key": "flashtap.templates.runtime",
    "check_template_response": "flashtap.templates.runtime",
    "expand_candidates": "flashtap.templates.runtime",
    "fallback_runtime_templates": "flashtap.templates.runtime",
    "has_db_templates": "flashtap.templates.runtime",
    "load_runtime_templates": "flashtap.templates.runtime",
    "split_candidate_key": "flashtap.templates.runtime",
    "LEGACY_SKILL_ALIASES": "flashtap.templates.seed",
    "NATIVE_BUILDERS": "flashtap.templates.seed",
    "PACK_SKILL_ALIASES": "flashtap.templates.seed",
    "build_verification_context": "flashtap.templates.seed",
    "canonical_skill": "flashtap.templates.seed",
    "legacy_to_template": "flashtap.templates.seed",
    "pack_skill": "flashtap.templates.seed",
    "seed_database": "flashtap.templates.seed",
    "spec_to_template": "flashtap.templates.seed",
}


def __getattr__(name: str) -> Any:
    mod_name = _EXPORTS.get(name)
    if mod_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    import importlib

    return getattr(importlib.import_module(mod_name), name)


__all__ = [
    "INTERACTIVE_MECHANICS",
    "LEGACY_SKILL_ALIASES",
    "NATIVE_BUILDERS",
    "PACK_SKILL_ALIASES",
    "BuiltTemplateRound",
    "LegacyParams",
    "PoolPickParams",
    "RuntimeTemplate",
    "TemplateCheckIn",
    "TemplateCheckOut",
    "TemplateRoundOut",
    "blind_built_round",
    "build_template_round",
    "build_verification_context",
    "built_round_to_api",
    "candidate_key",
    "canonical_skill",
    "check_template_response",
    "default_registry",
    "expand_candidates",
    "export_release_bundle",
    "fallback_runtime_templates",
    "has_db_templates",
    "import_release_bundle",
    "legacy_to_template",
    "load_runtime_templates",
    "pack_skill",
    "seed_database",
    "spec_to_template",
    "split_candidate_key",
    "strip_icon_prefix",
]
