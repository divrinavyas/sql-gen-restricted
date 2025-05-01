from datetime import datetime
from typing import Literal, Union


def get_timestamp(time_format=Literal[None, "string"],
                  string_format="%Y-%m-%dT%H:%M:%S%Z") -> Union[str, datetime]:
    """ Get current time stamp.
    :param string_format: string format
    :param time_format: The Format of the timestamp string; if None, returns datetime object, defaults to Literal[
    None, "string"] :type time_format: str | None, optional :param string_format: timestamp format string,
    defaults to "%Y-%m-%dT%H:%M:%S%Z" :type string_format: str, optional :return: timestamp :rtype: Union[str, datetime]
    """
    if time_format == "string":
        return datetime.now().strftime(string_format)
    else:
        return datetime.now()