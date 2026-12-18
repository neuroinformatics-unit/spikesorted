"""Validate postprocessing configuration."""

import inspect
import typing

import spikeinterface as si
import spikeinterface.core.sortinganalyzer as si_analyzer


def _validate_postprocessing_config(
    config: dict[str, dict[str, typing.Any]],
) -> dict[str, dict[str, typing.Any]]:
    """Check extension and option names against those SpikeInterface accepts."""
    if "quality_metrics" not in config:
        raise ValueError("postprocessing must include quality_metrics.")

    extension_names = si.get_available_analyzer_extensions()

    for section_name, options in config.items():
        if section_name == "compute_sparsity":
            # estimate_sparsity() silently ignores options it does not recognise.
            parameters = dict(inspect.signature(si.estimate_sparsity).parameters)
            # create_sorting_analyzer already supplies the last three arguments.
            for name in (
                "sorting",
                "recording",
                "job_kwargs",
                "peak_sign",
                "amplitude_mode",
                "main_channel_indices",
            ):
                del parameters[name]

        elif section_name in extension_names:
            extension_class = si_analyzer.get_extension_class(section_name)
            parameters = dict(inspect.signature(extension_class._set_params).parameters)
            del parameters["self"]

        else:
            raise ValueError(
                f"postprocessing.{section_name} is not recognised. Available: "
                f"{', '.join(['compute_sparsity', *extension_names])}."
            )

        # Some extensions, such as unit_locations, forward any option to their method.
        parameter_kinds = [parameter.kind for parameter in parameters.values()]
        if inspect.Parameter.VAR_KEYWORD in parameter_kinds:
            continue

        unknown_names = sorted(options.keys() - parameters.keys())
        if len(unknown_names) > 0:
            raise ValueError(
                f"postprocessing.{section_name} has unrecognised options: "
                f"{', '.join(unknown_names)}. "
                f"Available: {', '.join(parameters)}."
            )

    return config
