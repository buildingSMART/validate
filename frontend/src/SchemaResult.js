import * as React from 'react';
import { useEffect, useState } from 'react';
import { TreeView, TreeItem } from '@mui/x-tree-view';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import Checkbox from "@mui/material/Checkbox";
import Tooltip from '@mui/material/Tooltip';
import Paper from '@mui/material/Paper';
import Table from '@mui/material/Table';
import TableCell from '@mui/material/TableCell';
import TableContainer from '@mui/material/TableContainer';
import TableHead from '@mui/material/TableHead';
import TablePagination from '@mui/material/TablePagination';
import { statusToColor, severityToColor, severityToLabel, statusToLabel } from './mappings';
import { Link } from "react-router-dom";

function coerceToStr(v) {
  if (!v) {
    return '';
  }
  if (typeof v === 'string' || v instanceof String) {
    return v;
  }
  return JSON.stringify(v);
}

export default function SchemaResult({ summary, count, content, status, instances, outcomeLimit }) {
  const [data, setRows] = React.useState([])
  const [grouped, setGrouped] = useState([])
  const [page, setPage] = useState(0);  
  const [checked, setChecked] = useState(false);

  const handleChangePage = (_, newPage) => {
    setPage(newPage);
  };  

  const handleChangeChecked = (event) => {
    setChecked(event.target.checked);
    if (checked) {
      setPage(0);
    }
  };

  useEffect(() => {
    let grouped = [];
    let filteredContent = content.filter(function(el) {
      return checked || el.severity > 2; // all or warning/error only?
    });

    // sort & group
    filteredContent.sort((f1, f2) => f1.title > f2.title ? 1 : -1);
    for (let c of (filteredContent || [])) {
      if (grouped.length === 0 || (c.title) !== grouped[grouped.length-1][0]) {
        grouped.push([c.title,[]])
      }
      grouped[grouped.length-1][1].push(c);
    }
    setRows(grouped.slice(page * 10, page * 10 + 10))
    setGrouped(grouped)
  }, [page, content, checked]);

  function partialResultsOnly(rows) {
    let counts = Object.assign({}, count[0], count[1]);
    return counts[rows[0].title] > rows.length;
  }

  function occurrences(rows) {
    return Object.assign({}, count[0], count[1])[rows[0].title];
  }

  function getTitleSuffix(rows) {
    let counts = Object.assign({}, count[0], count[1]);
    console.log(rows[0].severity);
    let occurrences = counts[rows[0].title];
    let times = (occurrences > 1) ? ' times' : ' time';
    const warning_or_error = (rows[0].severity >= 3);
    return warning_or_error ? '(occurred ' + occurrences.toLocaleString() + times + ')' : '';
  }

  return (
    <div>
      <TableContainer sx={{ maxWidth: 850 }} component={Paper}>
        <Table>
          <TableHead>
            <TableCell colSpan={2} sx={{ borderColor: 'black', fontWeight: 'bold' }}>
              {summary}
            </TableCell>
            <TableCell sx={{ borderColor: 'black', fontSize: 'small', textAlign: 'right' }} >
              <Checkbox size='small'
                checked={checked}
                onChange={handleChangeChecked}
                tabIndex={-1}
                disableRipple
                color="default"
                label="test"
              />include Passed, Disabled and N/A &nbsp;
              <Tooltip title='This also shows Passed, Disabled and N/A rule results.'>
                <span style={{ display: 'inline-block'}}>
                  <span style={{fontSize: '.83em', verticalAlign: 'super'}}>ⓘ</span>
                </span>
              </Tooltip>
            </TableCell>
          </TableHead>
        </Table>
      </TableContainer>

      <Paper sx={{
          overflow: 'hidden',
            "width": "850px",
            "backgroundColor": statusToColor[status],
            ".MuiTreeItem-root .MuiTreeItem-root": { backgroundColor: "#ffffff80", overflow: "hidden" },
            ".MuiTreeItem-group .MuiTreeItem-content": { boxSizing: "border-box" },
            ".MuiTreeItem-group": { padding: "16px", marginLeft: 0 },
            "> li > .MuiTreeItem-content": { padding: "16px" },
            ".MuiTreeItem-content.Mui-expanded": { borderBottom: 'solid 1px black' },
            ".MuiTreeItem-group .MuiTreeItem-content.Mui-expanded": { borderBottom: 0 },
            ".caption" : { paddingTop: "1em", paddingBottom: "1em", textTransform: 'capitalize' },
            ".caption-suffix" : { paddingTop: "1em", paddingBottom: "1em", fontSize: '0.9em', textTransform: 'none', fontStyle: 'italic' },
            ".subcaption" : { visibility: "hidden", fontSize: '80%' },
            ".MuiTreeItem-content.Mui-expanded .subcaption" : { visibility: "visible" },
            "table": { borderCollapse: 'collapse', fontSize: '80%' },
            "td, th": { padding: '0.2em 0.5em', verticalAlign: 'top' },
            ".pre": {
              whiteSpace: 'pre-wrap',
              wordBreak: 'break-word',
              // overflowWrap: 'break-word'
            }
          }}>
          <div>
            { data.length
              ? data.map(([hd, rows]) => {
                  const hasSourceLine = rows.some(row => instances[row.instance_id]?.step_line)
                  return <TreeView 
                    defaultCollapseIcon={<ExpandMoreIcon />}
                    defaultExpandIcon={<ChevronRightIcon />}
                    >
                      <TreeItem 
                        nodeId={hd} 
                        label={
                          <div>
                            <div class='caption'>{rows[0].title} <span class='caption-suffix'>{getTitleSuffix(rows)}</span>
                            </div>
                            <div class='subcaption'>{rows[0].constraint_type !== 'schema' ? (coerceToStr(rows[0].msg)).split('\n')[0] : ''}
                            </div>
                          </div>}
                        sx={{ "backgroundColor": severityToColor[rows[0].severity] }}
                      >
                      { partialResultsOnly(rows) &&
                        <div>
                          ⓘ Note: a high number of occurrences were identified. Only the first {rows.length.toLocaleString()} occurrences are displayed below.
                          {outcomeLimit && occurrences(rows) === outcomeLimit ? ` For performance reasons, at most ${outcomeLimit.toLocaleString()} occurrences are counted per schema error and entity type.` : ''}
                          <br />
                          <br />
                        </div>
                      }
                      <table width='100%' style={{ 'text-align': 'left'}}>
                          <thead>
                            <tr><th>Id</th><th>Entity</th><th>Severity</th><th>Message</th>{hasSourceLine && <th>Line</th>}{hasSourceLine && <th>Source</th>}</tr>
                          </thead>
                          <tbody>
                          {rows.map((row, rowIndex) => {
                              const featureDescription = row.feature ? row.feature.replace(/^IFC\d{3}\s*-\s*/, '') : '';

                              return (
                                <tr key={rowIndex}>
                                  <td>{instances[row.instance_id] ? instances[row.instance_id].guid : '-'}</td>
                                  <td>{instances[row.instance_id] ? instances[row.instance_id].type : '-'}</td>
                                  {row.allowlisted
                                    ? <td><Link to="/allowlist">ⓘ Allowlisted</Link></td>
                                    : <td>{severityToLabel[row.severity]}</td>
                                  }
                                  <td>
                                    <span className='pre'>
                                      {featureDescription && row.expected && row.observed 
                                        ? `Description: ${featureDescription} ,  Expected: ${coerceToStr(row.expected)}, Observed: ${coerceToStr(row.observed)}`
                                        : (
                                            row.feature
                                              ? `${featureDescription}\n${coerceToStr(row.msg)}`
                                              : (row.constraint_type !== 'schema'
                                                  ? coerceToStr(row.msg).split('\n').slice(2).join('\n')
                                                  : coerceToStr(row.msg))
                                          )
                                      }
                                    </span>
                                  </td>
                                  {hasSourceLine && <td>{instances[row.instance_id]?.line ?? '-'}</td>}
                                  {hasSourceLine && <td style={{ 'fontFamily': 'monospace', 'wordBreak': 'break-all' }}>{instances[row.instance_id]?.step_line || '-'}</td>}
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </TreeItem>
                    </TreeView>
                })
                : <div style={{ margin: '0.5em 1em' }}>{statusToLabel[status]}</div> }
            {
              grouped.length && grouped.length > 0
              ? <TablePagination
                  sx={{display: 'flex', justifyContent: 'center', backgroundColor: statusToColor[status]}}
                  rowsPerPageOptions={[10]}
                  component="div"
                  count={grouped.length}
                  rowsPerPage={10}
                  page={page}
                  onPageChange={handleChangePage}
                />
              : null
            }
          </div>
        
      </Paper>
    </div>
  );
}