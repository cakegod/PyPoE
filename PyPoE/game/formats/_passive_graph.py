"""Binary decoding and graph operations shared by the passive tree readers."""

import struct
import warnings

from PyPoE.cli.console import console
from PyPoE.game.formats.common import AbstractFileReadOnly
from PyPoE.game.formats.dat import DatFile, RelationalReader
from PyPoE.support.mixins import ReprMixin

PSG_COL = "PassiveSkillGraphId"


class GraphGroupBase(ReprMixin):
    """
    Representation of a group in the passive skill tree graph.

    Groups are a "circle" in the passive at a given position containing all the
    relevant nodes.

    It is possible that a group only contains one node - this is common for the
    highway/pathway nodes.

    Parameters
    ----------
    x :  float
        x coordinate in the passive skill tree
    y :  float
        y coordinate in the passive skill tree
    id :  int
        id (index in list) of the this group
    nodes : list[GraphGroupNode]
        list of child :class:`GraphGroupNode` instances
    flag : bool
        ?
    """

    __slots__ = ()

    def __init__(self, x, y, id, flag):
        """
        Parameters
        ----------
        x :  float
            x coordinate in the passive skill tree
        y :  float
            y coordinate in the passive skill tree
        id :  int
            id (index in list) of the this group
        nodes : list[GraphGroupNode]
            list of child :class:`GraphGroupNode` instances
        flag : bool
            ?
        """
        self.x = x
        self.y = y
        self.id = id
        self.nodes = []
        self.flag = flag

    @property
    def point(self):
        """
        Returns a tuple containing the x and y coordinate.

        Returns
        -------
        tuple[int, int]
            Tuple containing the x and y coordinate
        """
        return self.x, self.y

    def _update_connections(self, dat_reader):
        """
        Updates the stored connections using the given dat_reader instance.

        Parameters
        ----------
        dat_reader: DatReader
            :class:`PyPoE.game.formats.dat.DatReader` instance
        """
        for node in self.nodes:
            node._update_connections(dat_reader)


class GraphGroupNodeBase(ReprMixin):
    """
    Representation of a single node in a :class:`GraphGroup`.

    A node contains the actual information about the passive skill value it
    holds and the connection as well the as the position within the group.

    .. warning::
        If the parent :class:`PSGFile` was instantiated with a valid
        'PassiveSkills.dat' :class:`PyPoE.game.formats.dat.DatFile` instance, the
        passive_skill and connections variables contain references to the
        respective row (i.e. a `PyPoE.game.formats.dat.DatRecord` instance) instead
        of the integer id.

    Parameters
    ----------
    parent :  GraphGroup
        parent :class:`GraphGroup` this node belongs to

    passive_skill : int or DatRecord
        passive skill node of this node

    radius :  int
        radius from the parent's x,y-position

    position : int
        position of the node in the group; together with the radius this creates
        a clockwise rotation from 0 to 11

    connections : list[int] or list[DatRecord]
        list of passive skill nodes this node is connected to
    """

    __slots__ = ()

    def __init__(self, parent, passive_skill, radius, position, connections, splines):
        """
        Parameters
        ----------
        parent :  GraphGroup
            parent :class:`GraphGroup` this node belongs to
        passive_skill :  int
            passive skill node id of this node
        radius :  int
            radius from the parent's x,y-position
        position :  int
            position of the node in the group; together with the radius this
            creates a clockwise rotation from 0 to 11
        connections : list[int]
            list of passive skill nodes ids this node is connected to
        splines : list[int]
            these numbers appear to control the curvature of the corresponding connection
        """
        self.parent = parent
        self.passive_skill = passive_skill
        self.radius = radius
        self.position = position
        self.connections = connections
        self.splines = splines

    def _update_connections(self, dat_reader):
        """
        Updates the stored connections using the given dat_reader instance.

        Parameters
        ----------
        dat_reader:  DatReader
            :class:`PyPoE.game.formats.dat.DatReader` instance
        """
        self.passive_skill = dat_reader.index[PSG_COL][self.passive_skill]
        for i, connection in enumerate(self.connections):
            self.connections[i] = dat_reader.index[PSG_COL][connection]


class PSGFileBase(AbstractFileReadOnly[None]):
    """
    Representation of a .psg (Passive Skill Tree Graph) file.

    Parameters
    ----------
    _passive_skills : None or DatReader
        reference to the :class:`PyPoE.game.formats.dat.DatReader` if specified
    root_passives : list[int] or list[DatRecord]
        list of root (starting class) passive nodes
    groups : list[GraphGroup]
        list of :class:`GraphGroup` instances
    """

    EXTENSION = ".psg"

    def __init__(self, passive_skills_dat_file=None, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.skills_per_orbit = []
        self.root_passives = []
        self.groups = []
        self.unk = []

        if isinstance(passive_skills_dat_file, DatFile):
            # TODO: check whether is read and raise exception
            self._passive_skills = passive_skills_dat_file.reader
        elif isinstance(passive_skills_dat_file, RelationalReader):
            self._passive_skills = self._from_relational_reader(passive_skills_dat_file)
        elif passive_skills_dat_file is None:
            self._passive_skills = passive_skills_dat_file
        else:
            raise ValueError(
                "passive_skills_dat_file must be a DatFile instance, a "
                "RelationalReader instance or None"
            )

        if self._passive_skills:
            self._passive_skills.build_index("PassiveSkillGraphId")

    def _read(self, buffer, *args, **kwargs):
        console("Parsing the .psg file...")
        data = buffer.read()
        offset = 0

        # version?
        self.unk = struct.unpack_from("<BB", data, offset=offset)
        offset += 2

        orbits = struct.unpack_from("<B", data, offset=offset)[0]
        self.skills_per_orbit = struct.unpack_from("<" + "B" * orbits, data, offset=offset + 1)
        offset += 1 + orbits

        root_length = struct.unpack_from("<I", data, offset=offset)[0]
        if root_length > 1000:
            raise ValueError(
                f"root_length is unrealistically large at {root_length}.\nStopping to prevent"
                " allocating too much memory"
            )
        offset += 4
        console(f"root_length is {root_length}")

        self.root_passives = []
        for _ in range(0, root_length):
            connection, curvature = struct.unpack_from("<II", data, offset=offset)
            self.root_passives.append(connection)
            if curvature:
                raise ValueError(
                    f"Unknown extra value {curvature} set for root passive {connection} at offset {offset}"
                )
            offset += 8

        group_length = struct.unpack_from("<I", data, offset=offset)[0]
        offset += 4

        self.groups = []
        for _ in range(group_length):
            group_offset = offset
            # This passive header format was divined by skipping root_length*4 bytes after the
            # root_length integer, and then figuring out which integer gave us a reasonable
            # (aka small) passive_length value
            x, y, flag, _unknown1, _unknown2, passive_length = struct.unpack_from(
                "<ffIIbI", data, offset=offset
            )
            offset += 4 * 2 + 4 + 4 * 2 + 1

            group = self._group_type(x=x, y=y, id=len(self.groups), flag=flag)

            for _j in range(0, passive_length):
                rowid, radius, position, connections_length = struct.unpack_from(
                    "<IIII", data, offset=offset
                )
                offset += 4 * 4
                if connections_length > 1000:
                    warnings.warn(
                        f"There are unrealistically many connections ({connections_length})"
                        f" for passive {rowid} at {group_offset}.\n"
                        f"Skipping to prevent allocating too much memory"
                    )
                    offset += 8 * connections_length
                else:
                    connections = []
                    splines = []
                    for _ in range(0, connections_length):
                        connection, curvature = struct.unpack_from("<Ii", data, offset=offset)
                        connections.append(connection)
                        splines.append(curvature)
                        offset += 8

                    node = self._node_type(
                        parent=group,
                        passive_skill=rowid,
                        radius=radius,
                        position=position,
                        connections=connections,
                        splines=splines,
                    )
                    group.nodes.append(node)

            self.groups.append(group)

        # Done parsing, finalize the connections if the dat file is specified
        if self._passive_skills is not None:
            for i, psg_id in enumerate(self.root_passives):
                self.root_passives[i] = self._passive_skills.index[PSG_COL][psg_id]

            for group in self.groups:
                group._update_connections(self._passive_skills)

    @property
    def is_read(self):
        return bool(self.groups)

    @property
    def passive_skills_dat_file(self):
        return self._passive_skills
