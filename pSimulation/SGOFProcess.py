"""SGOF process classes and functions for various parallelization modes."""

import glob, os, os.path, shutil, tempfile

from  pScientific.Arrays     import Array
from .ParallelizationOptions import HasFutures, HasMPI2, HasMultiprocessing

# . It does not seem that @staticmethod works for process functions.

#===================================================================================================================================
# . Properties.
#===================================================================================================================================
# . Process exit codes.
ProcessExitCode_Failure = -1
ProcessExitCode_Success =  0

# . Process task codes.
ProcessTaskCode_Exit              = -1
ProcessTaskCode_FunctionGradients =  0

# . The maximum time in seconds to wait for a process to finish when it is terminated.
_TerminationTimeOut = 10.0

#===================================================================================================================================
# . Scratch directories for external programs.
#===================================================================================================================================
# . QC models that run an external program (DFTB+, ORCA, xtb) keep the names of their job files in the |paths| attribute of their
# . QC state. These are determined when the QC model is defined and so are the same in all the processes of a pool, even when the
# . |randomJob| or |randomScratch| options are used. Each process must, therefore, change to a directory of its own.
def SGOFProcessScratchCreate ( objectiveFunction ):
    """Give the external QC programs of an objective function their own scratch directories.

    This must be called from within the process that is to do the calculations. The directories are returned.
    """
    directories = []
    systems     = [ objectiveFunction.system ]
    systems.extend ( [ subSystem.system for subSystem in ( getattr ( objectiveFunction, "subSystems", None ) or [] ) ] )
    for system in systems:
        state = getattr ( system, "qcState", None )
        paths = getattr ( state , "paths"  , None )
        if paths:
            # . ORCA and xtb have a root for the job files whereas DFTB+ has only a directory.
            if "Glob" in paths: old = os.path.dirname ( paths["Glob"] )
            else:               old = paths["Scratch"]
            os.makedirs ( old, exist_ok = True )
            new         = tempfile.mkdtemp ( dir = old, prefix = "process_{:d}_".format ( os.getpid ( ) ) )
            state.paths = { key : new if path == old else os.path.join ( new, os.path.basename ( path ) ) for ( key, path ) in paths.items ( ) }
            directories.append ( ( new, state.deleteJobFiles ) )
    return directories

def SGOFProcessScratchDelete ( directories ):
    """Delete process scratch directories, except for those that the user wants to keep or that have the files of a failed job."""
    for ( directory, deleteJobFiles ) in directories:
        if deleteJobFiles and ( len ( glob.glob ( os.path.join ( glob.escape ( directory ), "error_*" ) ) ) == 0 ):
            shutil.rmtree ( directory, ignore_errors = True )

#===================================================================================================================================
# . Futures process.
#===================================================================================================================================
if HasFutures:
    def SGOFProcessFuturesFunctionGradients ( objectiveFunction, x ):
        """Futures function and gradients."""
        g = Array.WithExtent ( len ( x ) ) ; g.Set ( 0.0 )
        # . The objective function is a new copy for each task.
        directories = SGOFProcessScratchCreate ( objectiveFunction )
        try:     f = objectiveFunction.FunctionGradients ( x, g )
        finally: SGOFProcessScratchDelete ( directories )
        return ( f, g )

#===================================================================================================================================
# . MPI2 process.
#===================================================================================================================================
if HasMPI2:
    class SGOFProcessMPI2:
        """A SGOF process based upon MPI2."""

        def __init__ ( self, parent = None, rank = None, options = {} ):
            """Constructor."""
            self.isActive = False
            self.parent   = parent
            self.rank     = rank
            self.results  = None
            self.__dict__.update ( options )

        def GetFunctionGradientsResults ( self, g ):
            """Get the results of a function/gradients task."""
            results = self.GetResults ( )
            if results is not None:
                if self.useBP:
                    self.parent.processPipe.Recv ( g, source = self.rank )
                    return results[0]
                else:
                    ( fP, gP ) = results
                    gP.CopyTo ( g )
                return fP
            else:
                return None

        def GetResults ( self ):
            """Get results if there are any."""
            results = self.results
            if results is not None:
                self.isActive = False
                self.results  = None
            return results

        def FunctionGradients ( self, x, wait = False ):
            """Function and gradients."""
            if not self.isActive:
                if self.useBP:
                    data = ( ProcessTaskCode_FunctionGradients, [] )
                    if wait:
                        self.parent.processPipe.send ( data, dest = self.rank )
                        self.parent.processPipe.Send ( x   , dest = self.rank )
                    else:
                        self.parent.processPipe.isend ( data, dest = self.rank )
                        self.parent.processPipe.Isend ( x   , dest = self.rank )
                else:
                    data = ( ProcessTaskCode_FunctionGradients, [ x ] )
                    if wait: self.parent.processPipe.send  ( data, dest = self.rank )
                    else:    self.parent.processPipe.isend ( data, dest = self.rank )
                self.isActive = True

        def HasResultsWaiting ( self ):
            """Check to see if there are results waiting."""
            waiting = self.isActive and self.parent.processPipe.Iprobe ( source = self.rank )
            if waiting:
                results = self.parent.processPipe.recv ( source = self.rank )
                if results[0] == ProcessExitCode_Failure:
                    raise ValueError ( "MPI2 process error: {:s}.".format ( results[1] ) )
                else:
                    self.results = results[1:]
            return waiting

        def Terminate ( self ):
            """Termination."""
            self.parent.processPipe.isend ( ( ProcessTaskCode_Exit, [] ), dest = self.rank )
            self.isActive = False
            self.parent   = None
            self.rank     = None

#===================================================================================================================================
# . Multiprocessing process.
#===================================================================================================================================
# . No useBP for the moment.
if HasMultiprocessing:
    import multiprocessing

    class SGOFProcessMultiprocessing:
        """A SGOF process based upon Python multiprocessing."""

        def __init__ ( self, objectiveFunction ):
            """Constructor."""
            ( parentReceiver, childSender ) = multiprocessing.Pipe ( duplex = False )
            ( childReceiver, parentSender ) = multiprocessing.Pipe ( duplex = False )
            process = multiprocessing.Process ( target = SGOFProcessMultiprocessingScript, args = ( objectiveFunction, childReceiver, childSender ) )
            process.daemon = True # . So that the process cannot outlive, or block the exit of, its parent.
            process.start ( )
            childReceiver.close ( ) # . These ends are only for the child.
            childSender.close   ( )
            self.isActive = False
            self.process  = process
            self.receiver = parentReceiver
            self.results  = None
            self.sender   = parentSender

        def GetFunctionGradientsResults ( self, g ):
            """Get the results of a function/gradients task."""
            results = self.GetResults ( )
            if results is not None:
                ( fP, gP ) = results
                gP.CopyTo ( g )
                return fP
            else:
                return None

        def GetResults ( self ):
            """Get results if there are any."""
            results = self.results
            if results is not None:
                self.isActive = False
                self.results  = None
            return results

        def FunctionGradients ( self, x, wait = False ):
            """Function and gradients."""
            if not self.isActive:
                self.sender.send ( ( ProcessTaskCode_FunctionGradients, [ x ] ) )
                self.isActive = True

        def HasResultsWaiting ( self ):
            """Check to see if there are results waiting."""
            if self.receiver.poll ( ):
                try:             results = self.receiver.recv ( )
                except EOFError: raise ValueError ( "Multiprocessing process error: the process stopped unexpectedly." )
                if results[0] == ProcessExitCode_Failure:
                    raise ValueError ( "Multiprocessing process error: {:s}.".format ( results[1] ) )
                else:
                    self.results = results[1:]
            return ( self.results is not None )

        def Terminate ( self ):
            """Termination."""
            if self.process is not None:
                try:            self.sender.send ( ( ProcessTaskCode_Exit, [] ) )
                except OSError: pass # . The process has already stopped.
                self.process.join   ( timeout = _TerminationTimeOut ) # . Allow time for the scratch files to be deleted.
                self.receiver.close ( )
                self.sender.close   ( )
                self.process = None

#===================================================================================================================================
# . Multiprocessing remote script.
#===================================================================================================================================
    def SGOFProcessMultiprocessingScript ( objectiveFunction, receiver, sender ):
        """Multiprocessing script."""
        # . Initialization.
        g = Array.WithExtent ( objectiveFunction.numberOfVariables ) ; g.Set ( 0.0 )
        directories = SGOFProcessScratchCreate ( objectiveFunction )
        # . Wait for tasks.
        try:
            while True:
                ( task, arguments ) = receiver.recv ( )
                if task == ProcessTaskCode_Exit:
                    break
                elif task == ProcessTaskCode_FunctionGradients:
                    try:
                        x = arguments[0]
                        f = objectiveFunction.FunctionGradients ( x, g )
                        sender.send ( ( ProcessExitCode_Success, f, g ) )
                    except Exception as error:
                        sender.send ( ( ProcessExitCode_Failure, "{:s}: {:s}".format ( error.__class__.__name__, str ( error ) ) ) )
                else:
                    sender.send ( ( ProcessExitCode_Failure, "Unrecognized task." ) )
        # . Finish up.
        finally:
            SGOFProcessScratchDelete ( directories )

#===================================================================================================================================
# . Run the script.
#===================================================================================================================================
if __name__ == "__main__" :
    pass
