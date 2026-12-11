"""CLI config utilities

Utilities to setup the config on the CLI interface.

Classes
-------------------------------------------------------------------------------

.. autoclass:: ConfigHelper
    :no-inherited-members:

.. autoclass:: ConfigKey

Exceptions
-------------------------------------------------------------------------------

.. autoclass:: ConfigError

.. autoclass:: SetupError
"""

import argparse
from collections.abc import Callable, Iterable
from enum import StrEnum
from typing import Literal, overload

from configobj import ConfigObj, Section
from validate import ValidateError, Validator

from PyPoE.game.constants import DISTRIBUTOR, VERSION
from PyPoE.support.config.validator import functions

__all__ = ["ConfigError", "ConfigHelper", "ConfigKey", "SetupError", "SetupFunction"]


class ConfigKey(StrEnum):
    """
    Name of a setting stored in the exporter config file.

    Passing a :class:`ConfigKey` instead of a plain string keeps typos out of
    ``get_option``/``set_option`` calls; the members are the option names used
    in the config file and on the command line.
    """

    VERSION = "version"
    DISTRIBUTOR = "distributor"
    GGPK_PATH = "ggpk_path"
    POE2_DATA_DIR = "poe2_data_dir"
    LANGUAGE = "language"
    OUT_DIR = "out_dir"
    TEMP_DIR = "temp_dir"


# Exceptions


class ConfigError(ValueError):
    pass


class SetupError(ValueError):
    pass


#: Called with the changed key, the new value and the previous value.
ConfigListener = Callable[[ConfigKey, object, object], None]

#: Called with the parsed command line arguments when a setup is performed.
SetupFunction = Callable[[argparse.Namespace], None]


# TODO: add link to configobj doc or doc the extra stuff separatly.
class ConfigHelper(ConfigObj):
    """
    Extended regular config obj that can perform special tasks and extended
    handling.

    Generally the new options should be used over the direct usage of inherited
    functions.
    """

    def __init__(self, *args: object, **kwargs: object) -> None:
        """
        Raises
        ------
        ValueError
            if the infile :py:class:`configobj.ConfigObj` parameter is not
            specified

        """
        if "infile" not in kwargs:
            raise ValueError("Must be initialized with infile")
        # Keep the specification in a local so it is never an optional value
        # here; ConfigObj itself stores it as ``ConfigObj | None``.
        specification = ConfigObj()
        kwargs["raise_errors"] = True
        kwargs["configspec"] = specification
        ConfigObj.__init__(self, *args, **kwargs)

        # Fix missing main sections
        for item in ("Config", "Setup"):
            if item not in self:
                self.update({item: {}})
            if item not in specification:
                specification.update({item: {}})

        self.validator = Validator()
        self.validator.functions.update(functions)
        self._listeners: dict[ConfigKey, list[ConfigListener]] = {}

    @property
    def _specification(self) -> ConfigObj:
        """Config specification, which is never missing after initialization."""
        specification = self.configspec
        if specification is None:
            raise ConfigError("Config specification is missing")
        return specification

    @property
    def option(self) -> Section:
        """
        Returns config option section from the config handler.

        Returns
        -------
        configobj.Section
        """
        return self["Config"]

    @property
    def optionspec(self) -> Section:
        """
        Returns config option specification section from the config handler.

        Returns
        -------
        configobj.Section
        """
        return self._specification["Config"]

    @property
    def setup(self) -> Section:
        """
        Returns config setup section from the config handler.

        Returns
        -------
        configobj.Section
        """
        return self["Setup"]

    @property
    def setupspec(self) -> Section:
        """
        Returns config setup specification section from the config handler.

        Returns
        -------
        configobj.Section
        """
        return self._specification["Setup"]

    def add_option(self, key: ConfigKey, specification: str) -> None:
        """
        Adds (registers) a new config option with the specified key and
        specification.
        The key must be unique.

        Parameters
        ----------
        key : ConfigKey
            key to use for storage
        specification : str
            config specification string for validating values for this key
        Raises
        ------
        KeyError
            if the key is a duplicate
        """
        if key in self.optionspec:
            raise KeyError("Duplicate key: %s" % key)
        self.optionspec[key] = specification

    @overload
    def get_option(
        self,
        key: Literal[
            ConfigKey.GGPK_PATH,
            ConfigKey.POE2_DATA_DIR,
            ConfigKey.LANGUAGE,
            ConfigKey.OUT_DIR,
            ConfigKey.TEMP_DIR,
        ],
        safe: bool = True,
    ) -> str: ...

    @overload
    def get_option(self, key: Literal[ConfigKey.VERSION], safe: bool = True) -> VERSION: ...

    @overload
    def get_option(
        self, key: Literal[ConfigKey.DISTRIBUTOR], safe: bool = True
    ) -> DISTRIBUTOR: ...

    def get_option(self, key: ConfigKey, safe: bool = True) -> object:
        """
        Returns the handled value for the specified key from the config.

        If the safe option is specified the function will check if any setups
        for the specified key need to be formed and raises an Error if the
        setup is pending. If False this behaviour is disabled

        .. warning::
            if the specified key is missing this method will shutdown the CLI
            with an error message to configure the key


        Parameters
        ----------
        key : ConfigKey
            key to retrieve the value for
        safe : bool
            whether to check setup is needed

        Returns
        -------
        object
            handled value

        Raises
        ------
        SetupError
            if the setup for the key was not performed
        """
        try:
            value = self.option[key]
        except KeyError:
            raise ConfigError(f"{key} is not set. Run: pypoe config set {key} VALUE") from None
        if safe and key in self.setup and self.setup[key]["performed"] is not True:
            raise SetupError(f"Setup for {key} has not been run. Run: pypoe setup perform")

        try:
            return self.validator.check(self.optionspec[key], value)
        except ValidateError as exc:
            raise ConfigError(f"Invalid {key}: {exc}") from exc

    def set_option(self, key: ConfigKey, value: object) -> None:
        """
        Sets the key to the specified value.

        The function will also take care of the following:
        - invalidate setups registered for this key, if any
        - validate the value
        - execute listeners

        Parameters
        ----------
        key : ConfigKey
            the option key to set
        value : object
            the value to set the key to
        Raises
        ------
        validate.ValidationError
            if the validation of the value failed
        """
        checked = self.validator.check(self.optionspec[key], value)
        self._option_changed(key, checked)
        self.option[key] = checked

    def unset_option(self, key: ConfigKey) -> None:
        """Remove a saved value and invalidate setup that depended on it."""
        self._option_changed(key, None)
        del self.option[key]

    def _option_changed(self, key: ConfigKey, value: object) -> None:
        if key in self.setup:
            self.setup[key]["performed"] = False
        for listener in self._listeners.get(key, ()):
            listener(key, value, self.option.get(key))

    def register_setup(
        self, key: ConfigKey, funcs: SetupFunction | Iterable[SetupFunction]
    ) -> None:
        """
        Registers one or multiple functions that will be called to perform
        the setup for the specified config key.

        This will also create the according setup keys if non existent

        .. note::
            Setup variables should be registered using this function before
            using any other 'setup' related functions.

        Parameters
        ----------
        key : ConfigKey
            config key to register the setup for
        funcs : callable or Iterable[callable]
            a function or iterable of functions to be called when the setup
            for the specified key is performed

        Raises
        ------
        TypeError
            if funcs is not callable

        """
        if key not in self.setup:
            self.setup.update(
                {
                    key: {
                        "performed": False,
                    },
                }
            )

        self.setupspec.update(
            {
                key: {
                    "performed": "boolean()",
                },
            }
        )

        setup_functions: tuple[SetupFunction, ...]
        if isinstance(funcs, Iterable):
            setup_functions = tuple(funcs)
            for function in setup_functions:
                if not callable(function):
                    raise TypeError("Callable expected.")
        elif not callable(funcs):
            raise TypeError("Callabe expected.")
        else:
            setup_functions = (funcs,)

        self.setup[key].functions = setup_functions

    def add_setup_listener(self, config_key: ConfigKey, function: ConfigListener) -> None:
        """
        Adds a listener for the specified config key that triggers when the
        config value was changed.

        Function should take 3 arguments:
        * key: The key that was changed
        * value: the new value
        * old_value: the old value

        Parameters
        ----------
        config_key : ConfigKey
            config key to register the listener for
        function : callable
            callable to add as listener

        Raises
        ------
        TypeError
            if function is not callable
        """
        if not callable(function):
            raise TypeError("Callabe expected.")

        listeners = self._listeners.setdefault(config_key, [])
        listeners.append(function)

    def add_setup_variable(
        self, setup_key: ConfigKey, variable_key: str, specification: str
    ) -> None:
        """
        Adds a setup variable, i.e. a variable related to a specific setup

        For example this is useful to store additional information required to
        check whether a new run of setup is needed.

        Parameters
        ----------
        setup_key : ConfigKey
            the setup key to register the variable for
        variable_key : str
            the key of the variable itself (must be unique)
        specification : str
            the config specification to use for the variable

        Raises
        ------
        KeyError
            if the setup key does not exist
        KeyError
            if the variable key is a duplicate

        """
        if setup_key not in self.setupspec:
            raise KeyError('Setup key "%s" is invalid' % setup_key)
        if variable_key in self.setupspec[setup_key]:
            raise KeyError("Duplicate key: %s" % variable_key)
        self.setupspec[setup_key][variable_key] = specification

    def get_setup_variable(self, setup_key: ConfigKey, variable_key: str) -> object:
        """
        Returns the stored variable for the specified setup key

        Parameters
        ----------
        setup_key : ConfigKey
            the setup key to retrieve the variable for
        variable_key : str
            the config key of the variable to retrieve

        Returns
        -------
        object
            the value of the variable
        """
        return self.setup[setup_key][variable_key]

    def set_setup_variable(self, setup_key: ConfigKey, variable_key: str, value: object) -> None:
        """
        Sets the value for the specified setup key and variable

        Parameters
        ----------
        setup_key : ConfigKey
            the setup key to set the variable for
        variable_key : str
            the config key of the variable to set
        value : object
            the value to set the variable to

        Raises
        ------
        validate.ValidationError
            if the validation of the value failed

        """
        # Raise ValidationError
        checked = self.validator.check(self.setupspec[setup_key][variable_key], value)
        self.setup[setup_key][variable_key] = checked

    def needs_setup(self, key: ConfigKey) -> bool:
        """
        Returns whether the specified config key requires setup or not.

        .. warning ::
            This does not return whether the setup is performed, only whether
            this is a config key that requires setup.

            If you want to know whether setup was performed use is_setup.

        Parameters
        ----------
        key : ConfigKey
            the setup key to check

        Returns
        -------
        bool
            True if setup needs to be performed
        """
        return key in self.setup

    def is_setup(self, variable: ConfigKey) -> bool:
        """
        Returns whether the specified config key has it's setup performed

        Parameters
        ----------
        variable : ConfigKey
            the setup key to check

        Returns
        -------
        bool
            True if setup is performed
        """
        return self.setup[variable]["performed"]

    def setup_or_raise(self, variable: ConfigKey) -> bool:
        """
        Returns True if setup is performed for the specified config variable
        and raises an error if it isn't.

        Parameters
        ----------
        variable : ConfigKey
            config variable to check against

        Returns
        -------
        True
            if setup is performed

        Raises
        ------
        SetupError
            if setup is not performed
        """
        if not self.is_setup(variable):
            raise SetupError("Setup for %s not performed" % variable)
        return True
