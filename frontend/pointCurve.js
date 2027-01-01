// Match response._point_table. Natural second derivatives determine the
// tangents. Limit them at very close points and at changes of direction.
export function pointPath(points){
  const n=points.length
  if(n<2)return ""
  const dx=[],slope=[],u=[],v=[],z=Array(n).fill(0),m=[]
  for(let i=0;i<n-1;i++){
    dx[i]=points[i+1][0]-points[i][0]
    if(dx[i]<=0)return ""
    slope[i]=(points[i+1][1]-points[i][1])/dx[i]
  }
  // Eliminate the tridiagonal interior before back substitution.
  u[0]=v[0]=0
  for(let i=1;i<n-1;i++){
    const k=2*(dx[i-1]+dx[i])-dx[i-1]*u[i-1]
    u[i]=dx[i]/k
    v[i]=(6*(slope[i]-slope[i-1])-dx[i-1]*v[i-1])/k
  }
  for(let i=n-2;i>0;i--)z[i]=v[i]-u[i]*z[i+1]
  for(let i=0;i<n-1;i++)m[i]=slope[i]-dx[i]*(2*z[i]+z[i+1])/6
  m[n-1]=slope[n-2]+dx[n-2]*z[n-2]/6
  for(let i=0;i<n-1;i++){
    const lower=Math.min(0,3*slope[i]),upper=Math.max(0,3*slope[i])
    for(const j of [i,i+1])m[j]=Math.max(lower,Math.min(m[j],upper))
  }
  let path=`M0 ${255-points[0][1]}H${points[0][0]}`
  for(let i=0;i<n-1;i++){
    const [x,y]=points[i],[r,s]=points[i+1],step=dx[i]/3
    path+=`C${x+step} ${255-y-m[i]*step} ${r-step} ${255-s+m[i+1]*step} ${r} ${255-s}`
  }
  return path+"H255"
}
