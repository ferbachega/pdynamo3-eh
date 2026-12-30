"""Check that parallel chain-of-states calculations with an external QC program give the correct image energies."""

import os, os.path

from Definitions      import outPath
from pBabel           import ExportTrajectory                         , \
                             ImportCoordinates3                       , \
                             ImportSystem
from pCore            import Clone                                    , \
                             logFile                                  , \
                             NotInstalledError                        , \
                             TestScriptExit_Fail                      , \
                             TestScriptExit_NotInstalled
from pMolecule        import SystemGeometryObjectiveFunction
from pMolecule.QCModel import QCModelXTB
from pSimulation      import ChainOfStatesOptimizePath_SystemGeometry , \
                             GrowingStringInitialPath                 , \
                             SGOFProcessPoolFactory

# . Parameters.
_EnergyTolerance   = 1.0e-3 # . kJ/mol.
_NumberOfImages    = 7
_NumberOfProcesses = 4

# . Header.
logFile.Header ( )

# . Paths.
bookPath = os.path.join ( os.getenv ( "PDYNAMO3_HOME" ), "examples", "book", "data" )
scratch  = os.path.join ( outPath, "parallelXTB" )
for path in ( outPath, scratch ):
    if not os.path.exists ( path ): os.mkdir ( path )

# . Define the system.
system = ImportSystem ( os.path.join ( bookPath, "mol", "cyclohexane_chair.mol" ) )
system.DefineQCModel ( QCModelXTB.WithOptions ( deleteJobFiles = True, scratch = scratch ) )
try:
    system.Energy ( )
except NotInstalledError:
    logFile.Paragraph ( "The xtb program is not installed." )
    TestScriptExit_NotInstalled ( )

# . Get an initial path.
reactants = ImportCoordinates3 ( os.path.join ( bookPath, "xyz", "cyclohexane_chair.xyz"     ) )
products  = ImportCoordinates3 ( os.path.join ( bookPath, "xyz", "cyclohexane_twistboat.xyz" ) )
path      = os.path.join ( outPath, "parallelXTB.ptGeo" )
system.coordinates3 = Clone ( reactants )
GrowingStringInitialPath ( system, _NumberOfImages, reactants, products, path, log = None )

# . Optimize the path in parallel.
report = ChainOfStatesOptimizePath_SystemGeometry ( system                                                                                              ,
                                                    ExportTrajectory ( path, system, append = True )                                                    ,
                                                    maximumIterations    = 200                                                                          ,
                                                    poolFactory          = SGOFProcessPoolFactory.WithOptions ( maximumProcesses = _NumberOfProcesses ,
                                                                                                                poolType = "Multiprocessing"          ) ,
                                                    rmsGradientTolerance = 0.5                                                                          )

# . Recalculate the energy of each image with a single process.
of           = SystemGeometryObjectiveFunction.FromSystem ( system )
maximumError = 0.0
for ( x, f ) in zip ( report["Path"].xI, report["Path"].functionValues ):
    of.VariablesPut ( x )
    maximumError = max ( maximumError, abs ( system.Energy ( log = None ) - f ) )
logFile.Paragraph ( "Maximum difference between parallel and serial image energies = {:.3e} kJ/mol.".format ( maximumError ) )

# . Footer.
logFile.Footer ( )
if ( not report["Converged"] ) or ( maximumError > _EnergyTolerance ): TestScriptExit_Fail ( )
