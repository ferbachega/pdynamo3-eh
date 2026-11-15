"""Classes for reading MOPAC ARC (archive) files.

This reader extracts the final Cartesian geometry from the
"FINAL GEOMETRY OBTAINED" block of a MOPAC .arc file.

Notes / limitations:

  * Only Cartesian geometry blocks are supported. MOPAC can also write the
    final geometry as a Z-matrix (internal coordinates); such files are not
    handled here and will raise an error.
  * MOPAC uses a free format: tokens may be separated by spaces, tabs or a
    single comma, and each Cartesian coordinate is normally followed by an
    optimisation flag ("0", "1", "+1", "-1" or "*"). These flags are skipped.
"""

from  pCore                 import logFile         , \
                                   LogFileActive   , \
                                   TextFileReader
from  pMolecule             import System
from  pScientific           import PeriodicTable
from  pScientific.Geometry3 import Coordinates3
from .ExportImport          import _Importer

#===================================================================================================================================
# . Parameters.
#===================================================================================================================================
# . The marker that introduces the final geometry block.
_FinalGeometryMarker = "FINAL GEOMETRY OBTAINED"

# . Tokens that are recognised as MOPAC coordinate optimisation flags.
_OptimisationFlags = ( "0", "1", "-1", "+1", "*" )

#===================================================================================================================================
# . ARC file reader class.
#===================================================================================================================================
class ARCFileReader ( TextFileReader ):
    """ARCFileReader is the class for MOPAC ARC files that are to be read."""

    _classLabel = "ARC File Reader"

    def Parse ( self, log = logFile ):
        """Parse the data on the file."""
        if not self.isParsed:
            # . Initialization.
            if LogFileActive ( log ): self.log = log
            # . Open the file.
            self.Open ( )
            try:
                # . Skip until the final geometry marker is found.
                self._SkipToFinalGeometry ( )
                # . Read the atom block.
                self.atomicNumbers = []
                rows               = []
                while True:
                    line = self.GetLine ( signalWarnings = False )
                    fields = self._ParseAtomLine ( line )
                    if fields is None:
                        # . A blank line before any atom is read is just spacing;
                        # . a non-atom line after atoms marks the end of the block.
                        if len ( self.atomicNumbers ) > 0: break
                        else:                              continue
                    ( atomicNumber, x, y, z ) = fields
                    self.atomicNumbers.append ( atomicNumber )
                    rows.append ( ( x, y, z ) )
                # . Build the coordinates.
                self.coordinates3 = Coordinates3.WithExtent ( len ( rows ) )
                for ( i, ( x, y, z ) ) in enumerate ( rows ):
                    self.coordinates3[i,0] = x
                    self.coordinates3[i,1] = y
                    self.coordinates3[i,2] = z
            except EOFError:
                pass
            # . Close the file.
            self.WarningStop ( )
            self.Close       ( )
            # . Set the parsed flag and some other options.
            self.isParsed = True
            self.log      = None

    def _SkipToFinalGeometry ( self ):
        """Advance the file to just after the final geometry marker."""
        while True:
            line = self.GetLine ( )                # . Raises EOFError at end of file.
            if _FinalGeometryMarker in line: return

    def _ParseAtomLine ( self, line ):
        """Try to interpret a line as a MOPAC Cartesian atom line.

        Returns ( atomicNumber, x, y, z ) on success or None otherwise.
        """
        if ( line is None ) or ( len ( line.strip ( ) ) == 0 ): return None
        # . Free format: comma is an allowed separator.
        tokens = line.replace ( ",", " " ).split ( )
        if len ( tokens ) < 4: return None
        # . First token must be a recognised element symbol.
        atomicNumber = PeriodicTable.AtomicNumber ( tokens[0] )
        if atomicNumber <= 0: return None
        rest = tokens[1:]
        # . Standard MOPAC layout: x flag y flag z flag ...
        if ( len ( rest ) >= 6 )            and \
           ( rest[1] in _OptimisationFlags ) and \
           ( rest[3] in _OptimisationFlags ) and \
           ( rest[5] in _OptimisationFlags ):
            try:    return ( atomicNumber, float ( rest[0] ), float ( rest[2] ), float ( rest[4] ) )
            except ValueError: return None
        # . Fallback: first three float-convertible tokens are the coordinates.
        coordinates = []
        for token in rest:
            try:    coordinates.append ( float ( token ) )
            except ValueError: pass
            if len ( coordinates ) == 3: break
        if len ( coordinates ) == 3:
            return ( atomicNumber, coordinates[0], coordinates[1], coordinates[2] )
        return None

    @classmethod
    def PathToCoordinates3 ( selfClass, path ):
        """Return the coordinates from a file."""
        inFile = selfClass.FromPath ( path )
        inFile.Parse ( )
        return inFile.ToCoordinates3 ( )

    @classmethod
    def PathToSystem ( selfClass, path ):
        """Return the system from a file."""
        inFile = selfClass.FromPath ( path )
        inFile.Parse ( )
        return inFile.ToSystem ( )

    def ToCoordinates3 ( self ):
        """Return a coordinates3 object."""
        if self.isParsed and hasattr ( self, "coordinates3" ): return self.coordinates3
        else:                                                  return None

    def ToSystem ( self ):
        """Return a system."""
        system = None
        if self.isParsed and hasattr ( self, "atomicNumbers" ) and ( len ( self.atomicNumbers ) > 0 ):
            system              = System.FromAtoms ( self.atomicNumbers )
            system.coordinates3 = self.ToCoordinates3 ( )
        return system

#===================================================================================================================================
# . Importer definitions.
#===================================================================================================================================
_Importer.AddHandler ( { Coordinates3 : ARCFileReader.PathToCoordinates3 ,
                         System       : ARCFileReader.PathToSystem       } ,
                       [ "arc", "ARC" ], "MOPAC ARC", defaultFunction = ARCFileReader.PathToSystem )

#===================================================================================================================================
# . Testing.
#===================================================================================================================================
if __name__ == "__main__":
    pass
